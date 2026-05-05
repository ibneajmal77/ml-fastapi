import json
import logging
import time
from datetime import UTC, datetime
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from redis.asyncio import Redis

from app.admin import AdminService
from app.analytics import OfflineAnalytics
from app.auth import Authenticator
from app.cache import SemanticCache
from app.config import Settings, get_settings
from app.context_builder import ContextBuilder
from app.costs import CostTracker
from app.experiments import ExperimentRegistry
from app.guards import BudgetGuard, RateLimiter
from app.ingestion import DocumentIngestionService
from app.llm import AzureOpenAIService
from app.logging_config import configure_logging
from app.memory import ConversationMemory
from app.metrics import (
    ACTIVE_PROMPT_VERSION,
    CACHE_POLICY_DECISIONS,
    CACHE_HITS,
    CACHE_LOOKUPS,
    ESTIMATED_COST,
    PROMPT_VARIANT_ASSIGNMENT,
    REQUEST_COUNTER,
    REQUEST_LATENCY,
    ROUTER_DECISIONS,
)
from app.prompts import PromptRegistry
from app.redaction import PiiRedactor
from app.retrieval import RetrievalIndex
from app.router import RequestRouter
from app.router_learning import RouterRegistry, RouterTrainer
from app.safety import SafetyPolicy
from app.secrets import SecretProvider
from app.schemas import (
    CacheEntry,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ExperimentAssignment,
    ExperimentOutcome,
    StreamingChunk,
    UsageStats,
)
from app.tools import ToolGateway
from app.tracing import TraceClient
from app.workflows import WorkflowEngine

LOGGER = logging.getLogger(__name__)


class CopilotService:
    def __init__(self, settings: Settings, redis_client: Redis) -> None:
        self.settings = settings
        self.redis = redis_client
        self.router = RequestRouter(
            large_model=settings.azure_openai_chat_deployment,
            small_model=settings.azure_openai_small_chat_deployment,
            enable_learned_router=settings.enable_learned_router,
            model_path=settings.router_model_path,
        )
        self.memory = ConversationMemory(
            redis_client=redis_client,
            ttl_seconds=settings.memory_ttl_seconds,
            max_turns=settings.memory_max_turns,
            summarizer=self._summarize_messages,
        )
        self.redactor = PiiRedactor()
        self.safety_policy = SafetyPolicy(enabled=settings.enable_safety_policy)
        self.context_builder = ContextBuilder(settings, self.safety_policy)
        self.budgets = BudgetGuard(settings)
        self.rate_limiter = RateLimiter(redis_client, settings)
        self.cache = SemanticCache(
            redis_client=redis_client,
            ttl_seconds=settings.semantic_cache_ttl_seconds,
            similarity_threshold=settings.semantic_cache_similarity_threshold,
            corpus_version=settings.semantic_cache_corpus_version,
            max_candidates=settings.semantic_cache_max_candidates,
        )
        self.llm = AzureOpenAIService(settings)
        self.tool_gateway = ToolGateway(settings, redis_client)
        self.retrieval = RetrievalIndex(redis_client, settings.semantic_cache_corpus_version)
        self.ingestion = DocumentIngestionService(self.llm, self.retrieval)
        self.workflows = WorkflowEngine(self.tool_gateway)
        self.tracing = TraceClient(settings)
        self.authenticator = Authenticator(settings)
        self.experiments = ExperimentRegistry(settings.experiment_registry_path, redis_client)
        self.prompts = PromptRegistry(settings, experiments=self.experiments)
        self.costs = CostTracker(settings, redis_client)
        self.analytics = OfflineAnalytics(redis_client)
        self.admin = AdminService(
            experiments=self.experiments,
            retrieval=self.retrieval,
            router_registry=RouterRegistry(settings.router_registry_path),
            router_trainer=RouterTrainer(
                dataset_path=settings.router_training_dataset,
                output_path=settings.router_model_path,
                eval_dataset_path=settings.router_eval_dataset,
            ),
            redis_client=redis_client,
        )

    async def warmup(self) -> None:
        if not self.settings.enable_warmup:
            return
        try:
            await self._get_query_embedding(self.settings.warmup_chat_message)
        except Exception:
            LOGGER.warning("warmup_embedding_failed")

    async def chat(self, request: ChatRequest) -> ChatResponse:
        budget = self.budgets.validate_message(request.message)
        safety = self.safety_policy.check_input(request.message)
        if not safety.allowed:
            return ChatResponse(
                route="refusal",
                model="policy",
                answer=self.safety_policy.refusal_message(safety),
                safety=safety.model_dump(),
            )
        sanitized_input = self.redactor.sanitize(request.message)
        request = request.model_copy(update={"message": sanitized_input.text})
        truncated_message, was_truncated = self.context_builder.truncate_user_input(request.message)
        request = request.model_copy(update={"message": truncated_message})
        budget.truncated = was_truncated
        budget.message = truncated_message
        await self.rate_limiter.check(request.tenant_id, request.user_id)
        decision = self.router.decide(request)
        await self._record_router_event(request, decision.route, decision.source, decision.confidence)
        prompt_selection = self.prompts.select(decision.route, request.user_id, request.session_id)
        await self._record_prompt_assignment(
            request=request,
            route=decision.route,
            version=prompt_selection.version,
            variant=prompt_selection.variant,
            experiment=prompt_selection.experiment,
        )
        history = self.context_builder.constrain_history(
            await self.memory.get_messages(request.user_id, request.session_id)
        )
        retrieval_results = await self._retrieve_context(request)
        if retrieval_results:
            history = history + [
                ChatMessage(
                    role="system",
                    content=self.safety_policy.sanitize_external_content(
                        "\n\n".join(f"{item.title}: {item.content}" for item in retrieval_results),
                        "retrieval",
                    ),
                )
            ]
        query_embedding = await self._get_query_embedding(request.message)
        cache_entry = await self._lookup_cache(
            request,
            decision.route,
            decision.deployment,
            prompt_selection.version,
            prompt_selection.variant,
            query_embedding,
        )
        if cache_entry is not None:
            await self._record_experiment_outcome(
                request=request,
                route=decision.route,
                variant=prompt_selection.variant,
                experiment=prompt_selection.experiment,
                latency_ms=0.0,
                success=True,
                score=1.0,
            )
            return ChatResponse(
                route=cache_entry.route,
                model=cache_entry.model,
                answer=cache_entry.answer,
                router_source=decision.source,
                cache_hit=True,
                prompt_version=cache_entry.prompt_version,
                prompt_variant=cache_entry.prompt_variant,
                experiment=prompt_selection.experiment,
                estimated_cost_usd=cache_entry.estimated_cost_usd,
                tool_results=cache_entry.tool_results,
                usage=cache_entry.usage,
                safety={**safety.model_dump(), "pii_redactions": sanitized_input.redactions, "truncated": was_truncated},
                retrieval_results=[item.model_dump() for item in retrieval_results],
            )
        trace = self.tracing.trace_request(
            name="copilot_chat",
            user_id=request.user_id,
            metadata={
                "route": decision.route,
                "session_id": request.session_id,
                "prompt_version": prompt_selection.version,
                "prompt_variant": prompt_selection.variant,
                "experiment": prompt_selection.experiment,
                "router_source": decision.source,
            },
        )
        start = time.perf_counter()

        if decision.allow_tools and self.settings.enable_tool_calls:
            answer, tool_results, usage = await self.llm.complete_with_tools(
                deployment=decision.deployment,
                system_prompt=prompt_selection.system_prompt,
                history=history,
                user_message=request.message,
                tool_gateway=self.tool_gateway,
                request=request,
                temperature=prompt_selection.temperature,
            )
        elif decision.structured_output:
            structured, usage = await self.llm.complete_structured(
                deployment=decision.deployment,
                system_prompt=prompt_selection.system_prompt,
                history=history,
                user_message=request.message,
                temperature=prompt_selection.temperature,
            )
            answer = structured.answer
            tool_results = [{"citations": structured.citations, "follow_up": structured.follow_up}]
        else:
            answer, usage = await self.llm.complete_text(
                deployment=decision.deployment,
                system_prompt=prompt_selection.system_prompt,
                history=history,
                user_message=request.message,
                temperature=prompt_selection.temperature,
            )
            tool_results = []

        await self.memory.append_messages(
            request.user_id,
            request.session_id,
            [
                ChatMessage(role="user", content=request.message),
                ChatMessage(role="assistant", content=answer),
            ],
        )
        await self.memory.summarize_if_needed(request.user_id, request.session_id)
        cost = self.costs.estimate(decision.deployment, usage)
        await self.costs.record(request.user_id, decision.route, decision.deployment, cost)
        ESTIMATED_COST.labels(route=decision.route, model=decision.deployment).inc(cost.estimated_cost_usd)
        response = ChatResponse(
            route=decision.route,
            model=decision.deployment,
            answer=answer,
            router_source=decision.source,
            cache_hit=False,
            prompt_version=prompt_selection.version,
            prompt_variant=prompt_selection.variant,
            experiment=prompt_selection.experiment,
            estimated_cost_usd=cost.estimated_cost_usd,
            tool_results=tool_results,
            usage=usage,
            safety={**safety.model_dump(), "pii_redactions": sanitized_input.redactions, "truncated": was_truncated},
            retrieval_results=[item.model_dump() for item in retrieval_results],
        )
        await self._store_cache(request, response, query_embedding)
        self.tracing.record_generation(
            trace=trace,
            model=decision.deployment,
            input_payload={
                "message": request.message,
                "history_length": len(history),
                "truncated": was_truncated,
                "pii_redactions": sanitized_input.redactions,
            },
            output_payload=response.model_dump(),
            usage={**usage.model_dump(), "estimated_cost_usd": cost.estimated_cost_usd},
        )
        LOGGER.info(
            "chat_completed",
            extra={
                "extra_fields": {
                    "user_id": request.user_id,
                    "tenant_id": request.tenant_id,
                    "route": decision.route,
                    "router_source": decision.source,
                    "input_chars": budget.input_chars,
                    "input_tokens": budget.input_tokens,
                    "truncated": was_truncated,
                    "pii_redactions": sanitized_input.redactions,
                    "estimated_cost_usd": cost.estimated_cost_usd,
                }
            },
        )
        duration = time.perf_counter() - start
        await self._record_experiment_outcome(
            request=request,
            route=decision.route,
            variant=prompt_selection.variant,
            experiment=prompt_selection.experiment,
            latency_ms=duration * 1000.0,
            success=True,
            score=1.0,
        )
        REQUEST_COUNTER.labels(route=decision.route, stream="false").inc()
        REQUEST_LATENCY.labels(route=decision.route, stream="false").observe(duration)
        return response

    async def stream_chat(self, request: ChatRequest) -> AsyncIterator[str]:
        self.budgets.validate_message(request.message)
        safety = self.safety_policy.check_input(request.message)
        if not safety.allowed:
            yield self._sse(
                StreamingChunk(
                    type="done",
                    data={"answer": self.safety_policy.refusal_message(safety), "safety": safety.model_dump()},
                )
            )
            return
        sanitized_input = self.redactor.sanitize(request.message)
        request = request.model_copy(update={"message": sanitized_input.text})
        truncated_message, was_truncated = self.context_builder.truncate_user_input(request.message)
        request = request.model_copy(update={"message": truncated_message})
        await self.rate_limiter.check(request.tenant_id, request.user_id)
        decision = self.router.decide(request)
        await self._record_router_event(request, decision.route, decision.source, decision.confidence)
        prompt_selection = self.prompts.select(decision.route, request.user_id, request.session_id)
        await self._record_prompt_assignment(
            request=request,
            route=decision.route,
            version=prompt_selection.version,
            variant=prompt_selection.variant,
            experiment=prompt_selection.experiment,
        )
        history = self.context_builder.constrain_history(
            await self.memory.get_messages(request.user_id, request.session_id)
        )
        retrieval_results = await self._retrieve_context(request)
        if retrieval_results:
            history = history + [
                ChatMessage(
                    role="system",
                    content=self.safety_policy.sanitize_external_content(
                        "\n\n".join(f"{item.title}: {item.content}" for item in retrieval_results),
                        "retrieval",
                    ),
                )
            ]
        query_embedding = await self._get_query_embedding(request.message)
        cache_entry = await self._lookup_cache(
            request,
            decision.route,
            decision.deployment,
            prompt_selection.version,
            prompt_selection.variant,
            query_embedding,
        )
        if cache_entry is not None:
            await self._record_experiment_outcome(
                request=request,
                route=decision.route,
                variant=prompt_selection.variant,
                experiment=prompt_selection.experiment,
                latency_ms=0.0,
                success=True,
                score=1.0,
            )
            yield self._sse(
                StreamingChunk(
                    type="done",
                    route=cache_entry.route,
                    model=cache_entry.model,
                    data={
                        "answer": cache_entry.answer,
                        "router_source": decision.source,
                        "cache_hit": True,
                        "prompt_version": cache_entry.prompt_version,
                        "prompt_variant": cache_entry.prompt_variant,
                        "experiment": prompt_selection.experiment,
                        "safety": {**safety.model_dump(), "pii_redactions": sanitized_input.redactions, "truncated": was_truncated},
                        "estimated_cost_usd": cache_entry.estimated_cost_usd,
                        "retrieval_results": [item.model_dump() for item in retrieval_results],
                    },
                )
            )
            return
        start = time.perf_counter()
        buffer: list[str] = []

        try:
            if decision.allow_tools and self.settings.enable_tool_calls:
                answer, tool_results, usage = await self.llm.complete_with_tools(
                    deployment=decision.deployment,
                    system_prompt=prompt_selection.system_prompt,
                    history=history,
                    user_message=request.message,
                    tool_gateway=self.tool_gateway,
                    request=request,
                    temperature=prompt_selection.temperature,
                )
                for item in tool_results:
                    yield self._sse(StreamingChunk(type="tool_result", data=item))
                buffer.append(answer)
                yield self._sse(
                    StreamingChunk(
                        type="token",
                        content=answer,
                        route=decision.route,
                        model=decision.deployment,
                    )
                )
            else:
                usage = None
                async for token in self.llm.stream_text(
                    deployment=decision.deployment,
                    system_prompt=prompt_selection.system_prompt,
                    history=history,
                    user_message=request.message,
                    temperature=prompt_selection.temperature,
                ):
                    buffer.append(token)
                    yield self._sse(
                        StreamingChunk(
                            type="token",
                            content=token,
                            route=decision.route,
                            model=decision.deployment,
                        )
                    )

            answer = "".join(buffer)
            await self.memory.append_messages(
                request.user_id,
                request.session_id,
                [
                    ChatMessage(role="user", content=request.message),
                    ChatMessage(role="assistant", content=answer),
                ],
            )
            await self.memory.summarize_if_needed(request.user_id, request.session_id)
            cost_value = 0.0
            if usage is not None:
                cost = self.costs.estimate(decision.deployment, usage)
                cost_value = cost.estimated_cost_usd
                await self.costs.record(request.user_id, decision.route, decision.deployment, cost)
                ESTIMATED_COST.labels(route=decision.route, model=decision.deployment).inc(cost_value)
            response = ChatResponse(
                route=decision.route,
                model=decision.deployment,
                answer=answer,
                router_source=decision.source,
                cache_hit=False,
                prompt_version=prompt_selection.version,
                prompt_variant=prompt_selection.variant,
                experiment=prompt_selection.experiment,
                estimated_cost_usd=cost_value,
                tool_results=tool_results if decision.allow_tools and self.settings.enable_tool_calls else [],
                usage=usage or UsageStats(),
                safety={**safety.model_dump(), "pii_redactions": sanitized_input.redactions, "truncated": was_truncated},
                retrieval_results=[item.model_dump() for item in retrieval_results],
            )
            await self._store_cache(request, response, query_embedding)
            duration = time.perf_counter() - start
            await self._record_experiment_outcome(
                request=request,
                route=decision.route,
                variant=prompt_selection.variant,
                experiment=prompt_selection.experiment,
                latency_ms=duration * 1000.0,
                success=True,
                score=1.0,
            )
            REQUEST_COUNTER.labels(route=decision.route, stream="true").inc()
            REQUEST_LATENCY.labels(route=decision.route, stream="true").observe(duration)
            payload: dict[str, Any] = {
                "answer": answer,
                "router_source": decision.source,
                "cache_hit": False,
                "prompt_version": prompt_selection.version,
                "prompt_variant": prompt_selection.variant,
                "experiment": prompt_selection.experiment,
                "safety": {**safety.model_dump(), "pii_redactions": sanitized_input.redactions, "truncated": was_truncated},
                "estimated_cost_usd": cost_value,
                "retrieval_results": [item.model_dump() for item in retrieval_results],
            }
            if usage is not None:
                payload["usage"] = usage.model_dump()
            yield self._sse(StreamingChunk(type="done", data=payload))
        except Exception as exc:
            yield self._sse(StreamingChunk(type="error", content=str(exc)))

    @staticmethod
    def _sse(chunk: StreamingChunk) -> str:
        return f"data: {json.dumps(chunk.model_dump(exclude_none=True))}\n\n"

    async def _lookup_cache(
        self,
        request: ChatRequest,
        route: str,
        model: str,
        prompt_version: str,
        prompt_variant: str,
        query_embedding: list[float] | None,
    ) -> CacheEntry | None:
        if not self.settings.enable_semantic_cache:
            return None
        CACHE_LOOKUPS.labels(route=route).inc()
        tenant_id = request.tenant_id
        match = await self.cache.lookup(
            tenant_id=tenant_id,
            user_id=request.user_id,
            route=route,
            model=model,
            prompt_version=prompt_version,
            prompt_variant=prompt_variant,
            query=request.message,
            query_embedding=query_embedding,
        )
        if match is None:
            await self.redis.rpush("cache:events", json.dumps({"route": route, "result": "miss"}))
            return None
        CACHE_HITS.labels(route=route).inc()
        await self.redis.rpush("cache:events", json.dumps({"route": route, "result": "hit"}))
        return match.entry

    async def _store_cache(
        self,
        request: ChatRequest,
        response: ChatResponse,
        query_embedding: list[float] | None,
    ) -> None:
        if not self.settings.enable_semantic_cache:
            return
        if not self.cache.should_cache(response.route, response.tool_results, response.estimated_cost_usd):
            CACHE_POLICY_DECISIONS.labels(route=response.route, decision="skip").inc()
            return
        CACHE_POLICY_DECISIONS.labels(route=response.route, decision="store").inc()
        tenant_id = request.tenant_id
        await self.cache.store(
            tenant_id=tenant_id,
            user_id=request.user_id,
            route=response.route,
            model=response.model,
            prompt_version=response.prompt_version,
            prompt_variant=response.prompt_variant,
            query=request.message,
            entry=CacheEntry(
                route=response.route,
                model=response.model,
                answer=response.answer,
                prompt_version=response.prompt_version,
                prompt_variant=response.prompt_variant,
                corpus_version=self.settings.semantic_cache_corpus_version,
                usage=response.usage,
                estimated_cost_usd=response.estimated_cost_usd,
                tool_results=response.tool_results,
            ),
            query_embedding=query_embedding,
        )

    async def _get_query_embedding(self, message: str) -> list[float] | None:
        if not self.settings.enable_semantic_cache:
            return None
        try:
            return await self.llm.embed_text(message)
        except Exception:
            return None

    async def _retrieve_context(self, request: ChatRequest):
        query = request.retrieval_query or request.message
        try:
            embedding = await self.llm.embed_text(query)
        except Exception:
            return []
        return await self.retrieval.search(request.tenant_id, embedding, principal_id=request.user_id, top_k=3)

    async def _summarize_messages(self, messages: list[ChatMessage]) -> str:
        return await self.llm.summarize_messages(
            messages=messages,
            model=self.settings.azure_openai_small_chat_deployment,
        )

    async def _record_prompt_assignment(
        self,
        request: ChatRequest,
        route: str,
        version: str,
        variant: str,
        experiment: str,
    ) -> None:
        PROMPT_VARIANT_ASSIGNMENT.labels(
            route=route,
            version=version,
            variant=variant,
            experiment=experiment,
        ).inc()
        ACTIVE_PROMPT_VERSION.labels(
            route=route,
            version=version,
            variant=variant,
            experiment=experiment,
        ).set(1)
        await self.experiments.log_assignment(
            ExperimentAssignment(
                experiment=experiment,
                route=route,
                variant=variant,
                user_id=request.user_id,
                session_id=request.session_id,
            )
        )

    async def _record_router_event(
        self,
        request: ChatRequest,
        route: str,
        source: str,
        confidence: float,
    ) -> None:
        ROUTER_DECISIONS.labels(route=route, source=source).inc()
        await self.redis.rpush(
            "router:decisions",
            json.dumps(
                {
                    "tenant_id": request.tenant_id,
                    "user_id": request.user_id,
                    "route": route,
                    "router_source": source,
                    "confidence": confidence,
                }
            ),
        )

    async def _record_experiment_outcome(
        self,
        request: ChatRequest,
        route: str,
        variant: str,
        experiment: str,
        latency_ms: float,
        success: bool,
        score: float,
    ) -> None:
        await self.experiments.log_outcome(
            ExperimentOutcome(
                experiment=experiment,
                route=route,
                variant=variant,
                user_id=request.user_id,
                session_id=request.session_id,
                score=score,
                latency_ms=latency_ms,
                success=success,
            )
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    secret_provider = SecretProvider(settings)
    await secret_provider.initialize()
    resolved_settings = await secret_provider.apply_runtime_secrets(settings)
    redis_client = Redis.from_url(resolved_settings.redis_url, decode_responses=True)
    app.state.settings = resolved_settings
    app.state.redis = redis_client
    app.state.secret_provider = secret_provider
    app.state.service = CopilotService(resolved_settings, redis_client)
    await app.state.service.warmup()
    LOGGER.info(
        "service_started",
        extra={
            "extra_fields": {
                "environment": resolved_settings.environment,
                "started_at": datetime.now(UTC).isoformat(),
            }
        },
    )
    try:
        yield
    finally:
        await secret_provider.close()
        await redis_client.aclose()
