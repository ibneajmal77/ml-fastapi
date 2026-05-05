from __future__ import annotations

import time

from openai import APIError, APITimeoutError, AsyncAzureOpenAI

from app.circuit_breaker import CircuitBreaker
from app.config import Settings
from app.context_builder import ContextBuilderService
from app.metrics import (
    GENERATION_ESTIMATED_COST_USD_TOTAL,
    GENERATION_LATENCY_SECONDS,
    GENERATION_REQUESTS_TOTAL,
)
from app.retry import retry_async
from app.schemas import (
    AnswerGenerationRequest,
    AnswerGenerationResponse,
    ContextAssemblyRequest,
)
from app.tracing import TraceManager


class AnswerGenerationService:
    def __init__(
        self,
        context_builder: ContextBuilderService,
        settings: Settings,
        tracer: TraceManager,
    ) -> None:
        self._context_builder = context_builder
        self._settings = settings
        self._tracer = tracer
        self._breaker = CircuitBreaker(
            failure_threshold=settings.circuit_breaker_failure_threshold,
            reset_seconds=settings.circuit_breaker_reset_seconds,
        )
        self._client: AsyncAzureOpenAI | None = None
        if settings.azure_openai_endpoint and settings.azure_openai_api_key:
            self._client = AsyncAzureOpenAI(
                azure_endpoint=settings.azure_openai_endpoint,
                api_key=settings.azure_openai_api_key,
                api_version=settings.azure_openai_api_version,
                timeout=settings.request_timeout_seconds,
                max_retries=0,
            )

    async def answer(self, request: AnswerGenerationRequest) -> AnswerGenerationResponse:
        provider = "azure_openai" if self._client is not None else "heuristic_fallback"
        model_name = self._settings.azure_openai_chat_deployment
        start = time.perf_counter()
        with self._tracer.span(
            "generation.answer",
            kind="generation",
            input_payload={"query": request.query, "history_turns": len(request.history)},
            metadata={"tenant_id": request.tenant_id, "provider": provider},
        ) as span:
            context = await self._context_builder.assemble(
                ContextAssemblyRequest(
                    tenant_id=request.tenant_id,
                    user_clearance=request.user_clearance,
                    user_departments=request.user_departments,
                    query=request.query,
                    retrieval=request.retrieval,
                    history=request.history,
                )
            )

            if not context.citations or not context.packed_context.strip():
                duration = time.perf_counter() - start
                GENERATION_REQUESTS_TOTAL.labels(provider=provider, outcome="not_found").inc()
                GENERATION_LATENCY_SECONDS.labels(provider=provider, model=model_name).observe(duration)
                response = AnswerGenerationResponse(
                    answer=self._settings.answer_not_found_message,
                    citations=[],
                    grounded=False,
                    model=model_name,
                    context=context,
                )
                span.annotate(output={"grounded": False, "citations": 0})
                return response

            answer = await self._generate_answer_text(request.query, context.packed_history, context.packed_context)
            grounded = answer.strip() != self._settings.answer_not_found_message
            duration = time.perf_counter() - start
            GENERATION_REQUESTS_TOTAL.labels(
                provider=provider,
                outcome="grounded" if grounded else "not_found",
            ).inc()
            GENERATION_LATENCY_SECONDS.labels(provider=provider, model=model_name).observe(duration)
            estimated_cost = self._estimate_generation_cost(
                query=request.query,
                history=context.packed_history,
                packed_context=context.packed_context,
                answer=answer,
                provider=provider,
            )
            if estimated_cost > 0:
                GENERATION_ESTIMATED_COST_USD_TOTAL.labels(provider=provider, model=model_name).inc(
                    estimated_cost
                )
            response = AnswerGenerationResponse(
                answer=answer,
                citations=context.citations,
                grounded=grounded,
                model=model_name,
                context=context,
            )
            span.annotate(
                metadata={"grounded": grounded, "citation_count": len(context.citations)},
                output={"answer_preview": answer[:200], "grounded": grounded},
            )
            return response

    async def _generate_answer_text(self, query: str, history: str, packed_context: str) -> str:
        if self._client is None:
            return self._heuristic_answer(packed_context)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a grounded enterprise knowledge assistant. "
                    "Answer only from the provided context. "
                    f"If the answer is missing, respond exactly with: {self._settings.answer_not_found_message}"
                ),
            },
        ]
        if history.strip():
            messages.append({"role": "system", "content": f"Conversation history:\n{history}"})
        messages.append({"role": "system", "content": f"Retrieved context:\n{packed_context}"})
        messages.append({"role": "user", "content": query})

        async def _request():
            return await self._client.chat.completions.create(
                model=self._settings.azure_openai_chat_deployment,
                temperature=self._settings.answer_temperature,
                max_tokens=self._settings.response_max_tokens,
                messages=messages,
            )

        try:
            response = await self._breaker.call(
                lambda: retry_async(
                    _request,
                    attempts=2,
                    delay_seconds=0.3,
                    retry_on=(APITimeoutError, APIError),
                )
            )
            content = (response.choices[0].message.content or "").strip()
            return content or self._settings.answer_not_found_message
        except Exception:
            return self._heuristic_answer(packed_context)

    def _heuristic_answer(self, packed_context: str) -> str:
        lines = [line.strip() for line in packed_context.splitlines() if line.strip()]
        content_lines = [line for line in lines if not line.startswith("[C")]
        if not content_lines:
            return self._settings.answer_not_found_message
        first = content_lines[0]
        return first[: max(20, self._settings.response_max_tokens * self._settings.approximate_chars_per_token)]

    def _estimate_generation_cost(
        self,
        *,
        query: str,
        history: str,
        packed_context: str,
        answer: str,
        provider: str,
    ) -> float:
        if provider != "azure_openai":
            return 0.0
        prompt_chars = len(query) + len(history) + len(packed_context)
        completion_chars = len(answer)
        prompt_tokens = max(1, prompt_chars // self._settings.approximate_chars_per_token)
        completion_tokens = max(1, completion_chars // self._settings.approximate_chars_per_token)
        return (
            (prompt_tokens / 1000.0) * self._settings.generation_prompt_cost_per_1k_tokens_usd
            + (completion_tokens / 1000.0) * self._settings.generation_completion_cost_per_1k_tokens_usd
        )
