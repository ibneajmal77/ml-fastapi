from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.auth import AuthService
from app.cache import RedisClient
from app.chunking import Chunker
from app.config import Settings, get_settings
from app.context_builder import ContextBuilderService
from app.db import PostgresClient
from app.embeddings import EmbeddingService
from app.freshness import BackgroundIndexWorker, FreshnessService
from app.generation import AnswerGenerationService
from app.guards import RateLimitGuard
from app.ingestion import IngestionService
from app.logging_config import configure_logging
from app.metrics import POSTGRES_HEALTH, REDIS_HEALTH
from app.parsers import DocumentParser
from app.query_expansion import QueryExpansionService
from app.rerank import RerankerService
from app.retrieval_eval import RagEvaluator
from app.retrieval import RetrievalService
from app.schemas import ComponentStatus, FoundationInfoResponse, HealthResponse
from app.secrets import SecretResolver
from app.tracing import TraceManager


class RagFoundationService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.postgres = PostgresClient(settings)
        self.redis = RedisClient(settings)
        self.tracer = TraceManager(settings)
        self.secrets = SecretResolver(settings)
        self.auth = AuthService(settings)
        self.rate_limit = RateLimitGuard(self.redis, settings)
        self.parser = DocumentParser(settings)
        self.chunker = Chunker(settings)
        self.embeddings = EmbeddingService(settings)
        self.query_expansion = QueryExpansionService(settings)
        self.reranker = RerankerService(settings, self.tracer, self.redis)
        self.retrieval = RetrievalService(
            self.postgres,
            self.embeddings,
            self.query_expansion,
            self.reranker,
            settings,
            self.tracer,
            self.redis,
        )
        self.context_builder = ContextBuilderService(self.retrieval, self.postgres, settings, self.tracer)
        self.generation = AnswerGenerationService(self.context_builder, settings, self.tracer)
        self.retrieval_eval = RagEvaluator(
            settings,
            retrieval=self.retrieval,
            generation=self.generation,
        )
        self.ingestion = IngestionService(
            self.postgres,
            self.parser,
            self.chunker,
            self.embeddings,
            settings.ingestion_max_file_bytes,
        )
        self.freshness = FreshnessService(
            self.postgres,
            self.ingestion,
            self.redis,
            source_recheck_interval_minutes=settings.source_recheck_interval_minutes,
            full_reindex_interval_hours=settings.full_reindex_interval_hours,
        )
        self.background_index_worker = (
            BackgroundIndexWorker(self.freshness, settings.background_index_poll_seconds)
            if settings.enable_background_indexing
            else None
        )

    async def startup(self) -> None:
        configure_logging(self.settings.log_level)
        await self.secrets.resolve()
        await self.postgres.connect()
        await self.postgres.init_schema()
        await self.redis.connect()
        if self.background_index_worker is not None:
            self.background_index_worker.start()

    async def shutdown(self) -> None:
        if self.background_index_worker is not None:
            await self.background_index_worker.stop()
        await self.tracer.flush()
        await self.postgres.close()
        await self.redis.close()

    async def health(self) -> HealthResponse:
        components: list[ComponentStatus] = []

        postgres_ok = await self.postgres.ping()
        redis_ok = await self.redis.ping()

        POSTGRES_HEALTH.set(1 if postgres_ok else 0)
        REDIS_HEALTH.set(1 if redis_ok else 0)

        components.append(
            ComponentStatus(
                name="postgres",
                ok=postgres_ok,
                detail="Connected to PostgreSQL" if postgres_ok else "PostgreSQL unavailable",
            )
        )
        components.append(
            ComponentStatus(
                name="redis",
                ok=redis_ok,
                detail="Connected to Redis" if redis_ok else "Redis unavailable",
            )
        )

        status = "ok" if all(component.ok for component in components) else "degraded"
        return HealthResponse(
            status=status,
            service=self.settings.app_name,
            environment=self.settings.environment,
            components=components,
        )

    def foundation_info(self) -> FoundationInfoResponse:
        return FoundationInfoResponse(
            project="Project 2: Enterprise RAG Knowledge Assistant",
            stage="Foundation + Ingestion + Embeddings + Storage + Retrieval + Freshness + Evaluation + Observability + Performance + Hardening",
            description=(
                "Base service scaffold with FastAPI, configuration, metrics, infrastructure "
                "connectivity, ingestion, parent-child chunk generation, chunk embeddings, "
                "pgvector-backed storage, dense/keyword/hybrid retrieval, advanced retrieval, "
                "reranking, context assembly, grounded answer generation, incremental reindexing, "
                "delete cleanup, background freshness polling, query-time tenant and "
                "department-aware access enforcement, RAG evaluation gates, and "
                "Langfuse-compatible tracing plus Prometheus-ready observability, retrieval caching, "
                "rerank caching, latency-oriented concurrency, auth/rate-limit hardening, "
                "secret resolution, and circuit-breaker-based failure control."
            ),
            next_goals=[
                "Streaming answer generation",
                "Admin and operational APIs",
                "Scale testing and retrieval tuning",
                "Enterprise connector expansion",
            ],
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    service = RagFoundationService(get_settings())
    await service.startup()
    app.state.service = service
    try:
        yield
    finally:
        await service.shutdown()
