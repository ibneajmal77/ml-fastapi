from __future__ import annotations

import asyncio
from collections.abc import Iterable
import time

from app.cache import RedisClient
from app.config import Settings
from app.db import PostgresClient
from app.embeddings import EmbeddingService
from app.metrics import (
    ADVANCED_RETRIEVAL_REQUESTS_TOTAL,
    CACHE_OPERATIONS_TOTAL,
    RETRIEVAL_HITS_TOTAL,
    RETRIEVAL_LATENCY_SECONDS,
    RETRIEVAL_REQUESTS_TOTAL,
)
from app.query_expansion import QueryExpansionService
from app.rerank import RerankerService
from app.schemas import RetrievalHit, RetrievalRequest, RetrievalResponse
from app.tracing import TraceManager


class RetrievalService:
    def __init__(
        self,
        postgres: PostgresClient,
        embeddings: EmbeddingService,
        query_expansion: QueryExpansionService,
        reranker: RerankerService,
        settings: Settings,
        tracer: TraceManager,
        cache: RedisClient,
    ) -> None:
        self._postgres = postgres
        self._embeddings = embeddings
        self._query_expansion = query_expansion
        self._reranker = reranker
        self._settings = settings
        self._tracer = tracer
        self._cache = cache

    async def search(self, request: RetrievalRequest) -> RetrievalResponse:
        start = time.perf_counter()
        with self._tracer.span(
            "retrieval.search",
            input_payload={"query": request.query, "mode": request.mode, "top_k": request.top_k},
            metadata={"tenant_id": request.tenant_id},
        ) as span:
            self._validate_access_scope(request)
            cache_key = self._cache.make_key(
                "retrieval",
                {
                    "tenant_id": request.tenant_id,
                    "clearance": request.user_clearance,
                    "departments": sorted(request.user_departments),
                    "query": request.query,
                    "mode": request.mode,
                    "top_k": request.top_k,
                    "dense_top_k": request.dense_top_k,
                    "keyword_top_k": request.keyword_top_k,
                    "use_multi_query": request.use_multi_query,
                    "use_hyde": request.use_hyde,
                    "filters": request.filters.model_dump(mode="json"),
                    "embedding_version": request.filters.embedding_version or self._settings.embedding_version,
                    "rerank_model": self._settings.cohere_rerank_model,
                },
            )
            if self._settings.enable_retrieval_cache:
                cached = await self._cache.get_json(cache_key)
                if isinstance(cached, dict):
                    CACHE_OPERATIONS_TOTAL.labels(cache_name="retrieval", outcome="hit").inc()
                    response = RetrievalResponse.model_validate(cached)
                    response = response.model_copy(update={"cache_hit": True})
                    span.annotate(metadata={"cache_hit": True, "hit_count": len(response.hits)})
                    RETRIEVAL_REQUESTS_TOTAL.labels(mode=request.mode).inc()
                    RETRIEVAL_HITS_TOTAL.labels(mode=request.mode).inc(len(response.hits))
                    RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="total").observe(
                        time.perf_counter() - start
                    )
                    return response
                CACHE_OPERATIONS_TOTAL.labels(cache_name="retrieval", outcome="miss").inc()

            dense_top_k = request.dense_top_k or max(
                self._settings.retrieval_dense_top_k, self._settings.rerank_candidate_count
            )
            keyword_top_k = request.keyword_top_k or max(
                self._settings.retrieval_keyword_top_k, self._settings.rerank_candidate_count
            )
            top_k = request.top_k or self._settings.retrieval_default_top_k

            if request.use_multi_query or request.use_hyde:
                hits, advanced_summary = await self._advanced_candidates(
                    request=request,
                    dense_top_k=dense_top_k,
                    keyword_top_k=keyword_top_k,
                    top_k=max(self._settings.rerank_candidate_count, top_k),
                )
            else:
                hits = await self._baseline_candidates(
                    request=request,
                    dense_top_k=dense_top_k,
                    keyword_top_k=keyword_top_k,
                    top_k=max(self._settings.rerank_candidate_count, top_k),
                )
                advanced_summary = {
                    "multi_query_used": False,
                    "multi_query_variants": [],
                    "hyde_used": False,
                    "hyde_query": None,
                    "baseline_candidate_count": len(hits),
                    "advanced_candidate_count": len(hits),
                    "deduped_candidate_count": len(hits),
                }

            rerank_top_n = min(top_k, self._settings.rerank_top_n)
            rerank_result = await self._reranker.rerank(
                query=request.query,
                hits=hits[: self._settings.rerank_candidate_count],
                top_n=rerank_top_n,
            )
            hits = rerank_result.hits

            RETRIEVAL_REQUESTS_TOTAL.labels(mode=request.mode).inc()
            RETRIEVAL_HITS_TOTAL.labels(mode=request.mode).inc(len(hits))
            RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="total").observe(
                time.perf_counter() - start
            )
            response = RetrievalResponse(
                tenant_id=request.tenant_id,
                query=request.query,
                mode=request.mode,
                top_k=top_k,
                hits=hits,
                rerank=rerank_result.summary,
                advanced=advanced_summary,
                cache_hit=False,
            )
            if self._settings.enable_retrieval_cache:
                await self._cache.set_json(
                    cache_key,
                    response.model_dump(mode="json"),
                    ttl_seconds=self._settings.retrieval_cache_ttl_seconds,
                )
                CACHE_OPERATIONS_TOTAL.labels(cache_name="retrieval", outcome="write").inc()
            span.annotate(
                metadata={
                    "hit_count": len(hits),
                    "advanced": request.use_multi_query or request.use_hyde,
                    "cache_hit": False,
                },
                output={"hit_count": len(hits)},
            )
            return response

    async def _baseline_candidates(
        self,
        *,
        request: RetrievalRequest,
        dense_top_k: int,
        keyword_top_k: int,
        top_k: int,
    ) -> list[RetrievalHit]:
        start = time.perf_counter()
        if request.mode == "dense":
            results = (await self._dense(request, dense_top_k))[:top_k]
            RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="baseline").observe(
                time.perf_counter() - start
            )
            return results
        if request.mode == "keyword":
            results = (await self._keyword(request, keyword_top_k))[:top_k]
            RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="baseline").observe(
                time.perf_counter() - start
            )
            return results
        dense_hits, keyword_hits = await asyncio.gather(
            self._dense(request, dense_top_k),
            self._keyword(request, keyword_top_k),
        )
        results = self._rrf_fuse(dense_hits, keyword_hits, top_k=top_k)
        RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="baseline").observe(
            time.perf_counter() - start
        )
        return results

    async def _advanced_candidates(
        self,
        *,
        request: RetrievalRequest,
        dense_top_k: int,
        keyword_top_k: int,
        top_k: int,
    ) -> tuple[list[RetrievalHit], dict[str, object]]:
        start = time.perf_counter()
        baseline_hits = await self._baseline_candidates(
            request=request,
            dense_top_k=dense_top_k,
            keyword_top_k=keyword_top_k,
            top_k=top_k,
        )
        merged_hits = list(baseline_hits)
        summary: dict[str, object] = {
            "multi_query_used": False,
            "multi_query_variants": [],
            "hyde_used": False,
            "hyde_query": None,
            "baseline_candidate_count": len(baseline_hits),
            "advanced_candidate_count": len(baseline_hits),
            "deduped_candidate_count": len(baseline_hits),
        }

        if request.use_multi_query:
            ADVANCED_RETRIEVAL_REQUESTS_TOTAL.labels(feature="multi_query").inc()
            variants = await self._query_expansion.multi_query(request.query)
            summary["multi_query_used"] = True
            summary["multi_query_variants"] = variants
            for variant in variants:
                if variant.strip().lower() == request.query.strip().lower():
                    continue
                merged_hits.extend(
                    await self._search_for_text(
                        request=request,
                        query_text=variant,
                        dense_top_k=dense_top_k,
                        keyword_top_k=keyword_top_k,
                        top_k=top_k,
                    )
                )

        if request.use_hyde:
            ADVANCED_RETRIEVAL_REQUESTS_TOTAL.labels(feature="hyde").inc()
            hyde_query = await self._query_expansion.hyde_document(request.query)
            summary["hyde_used"] = True
            summary["hyde_query"] = hyde_query
            merged_hits.extend(
                await self._dense_for_text(
                    request=request,
                    query_text=hyde_query,
                    top_k=dense_top_k,
                )
            )

        summary["advanced_candidate_count"] = len(merged_hits)
        deduped = self._dedupe_hits(merged_hits)
        summary["deduped_candidate_count"] = len(deduped)
        RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="advanced").observe(
            time.perf_counter() - start
        )
        return deduped[:top_k], summary

    async def _search_for_text(
        self,
        *,
        request: RetrievalRequest,
        query_text: str,
        dense_top_k: int,
        keyword_top_k: int,
        top_k: int,
    ) -> list[RetrievalHit]:
        if request.mode == "dense":
            return (await self._dense_for_text(request=request, query_text=query_text, top_k=dense_top_k))[:top_k]
        if request.mode == "keyword":
            return (await self._keyword_for_text(request=request, query_text=query_text, top_k=keyword_top_k))[:top_k]
        dense_hits, keyword_hits = await asyncio.gather(
            self._dense_for_text(request=request, query_text=query_text, top_k=dense_top_k),
            self._keyword_for_text(request=request, query_text=query_text, top_k=keyword_top_k),
        )
        return self._rrf_fuse(dense_hits, keyword_hits, top_k=top_k)

    async def _dense(self, request: RetrievalRequest, top_k: int) -> list[RetrievalHit]:
        return await self._dense_for_text(request=request, query_text=request.query, top_k=top_k)

    async def _dense_for_text(
        self,
        *,
        request: RetrievalRequest,
        query_text: str,
        top_k: int,
    ) -> list[RetrievalHit]:
        start = time.perf_counter()
        with self._tracer.span(
            "retrieval.dense",
            input_payload={"query": query_text[:200], "top_k": top_k},
            metadata={"mode": request.mode},
        ):
            embedded = await self._embeddings.embed_query(query_text)
            if not embedded.vectors:
                return []
            rows = await self._postgres.dense_retrieval(
                tenant_id=request.tenant_id,
                user_clearance=request.user_clearance,
                user_departments=request.user_departments,
                query_vector=embedded.vectors[0],
                top_k=top_k,
                owner_dept=request.filters.owner_dept,
                source_uri=request.filters.source_uri,
                tags=request.filters.tags,
                chunk_level=request.filters.chunk_level,
                embedding_version=request.filters.embedding_version or embedded.version,
            )
            RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="dense").observe(
                time.perf_counter() - start
            )
            return [RetrievalHit(**row) for row in rows]

    async def _keyword(self, request: RetrievalRequest, top_k: int) -> list[RetrievalHit]:
        return await self._keyword_for_text(request=request, query_text=request.query, top_k=top_k)

    async def _keyword_for_text(
        self,
        *,
        request: RetrievalRequest,
        query_text: str,
        top_k: int,
    ) -> list[RetrievalHit]:
        start = time.perf_counter()
        with self._tracer.span(
            "retrieval.keyword",
            input_payload={"query": query_text[:200], "top_k": top_k},
            metadata={"mode": request.mode},
        ):
            rows = await self._postgres.keyword_retrieval(
                tenant_id=request.tenant_id,
                user_clearance=request.user_clearance,
                user_departments=request.user_departments,
                query_text=query_text,
                language=self._settings.retrieval_keyword_language,
                top_k=top_k,
                owner_dept=request.filters.owner_dept,
                source_uri=request.filters.source_uri,
                tags=request.filters.tags,
                chunk_level=request.filters.chunk_level,
                embedding_version=request.filters.embedding_version,
            )
            RETRIEVAL_LATENCY_SECONDS.labels(mode=request.mode, stage="keyword").observe(
                time.perf_counter() - start
            )
            return [RetrievalHit(**row) for row in rows]

    def _rrf_fuse(
        self,
        dense_hits: Iterable[RetrievalHit],
        keyword_hits: Iterable[RetrievalHit],
        *,
        top_k: int,
    ) -> list[RetrievalHit]:
        k = self._settings.retrieval_rrf_k
        fused: dict[str, RetrievalHit] = {}

        for rank, hit in enumerate(dense_hits, start=1):
            key = str(hit.chunk_id)
            score = 1.0 / (k + rank)
            existing = fused.get(key)
            if existing is None:
                fused[key] = hit.model_copy(update={"fused_score": score})
            else:
                fused[key] = existing.model_copy(update={"fused_score": (existing.fused_score or 0.0) + score})

        for rank, hit in enumerate(keyword_hits, start=1):
            key = str(hit.chunk_id)
            score = 1.0 / (k + rank)
            existing = fused.get(key)
            if existing is None:
                fused[key] = hit.model_copy(update={"fused_score": score})
            else:
                fused[key] = hit.model_copy(
                    update={
                        "dense_score": existing.dense_score if existing.dense_score is not None else hit.dense_score,
                        "keyword_score": hit.keyword_score if hit.keyword_score is not None else existing.keyword_score,
                        "fused_score": (existing.fused_score or 0.0) + score,
                    }
                )

        ranked = sorted(fused.values(), key=lambda item: item.fused_score or 0.0, reverse=True)
        return ranked[:top_k]

    @staticmethod
    def _dedupe_hits(hits: Iterable[RetrievalHit]) -> list[RetrievalHit]:
        deduped: dict[str, RetrievalHit] = {}
        for hit in hits:
            key = str(hit.chunk_id)
            existing = deduped.get(key)
            if existing is None:
                deduped[key] = hit
                continue
            deduped[key] = hit.model_copy(
                update={
                    "dense_score": RetrievalService._best(existing.dense_score, hit.dense_score),
                    "keyword_score": RetrievalService._best(existing.keyword_score, hit.keyword_score),
                    "fused_score": RetrievalService._best(existing.fused_score, hit.fused_score),
                    "rerank_score": RetrievalService._best(existing.rerank_score, hit.rerank_score),
                    "metadata": {**existing.metadata, **hit.metadata},
                }
            )
        ranked = sorted(
            deduped.values(),
            key=lambda item: (
                item.rerank_score or item.fused_score or item.dense_score or item.keyword_score or 0.0
            ),
            reverse=True,
        )
        return ranked

    @staticmethod
    def _best(left: float | None, right: float | None) -> float | None:
        if left is None:
            return right
        if right is None:
            return left
        return max(left, right)

    @staticmethod
    def _validate_access_scope(request: RetrievalRequest) -> None:
        normalized_departments = {
            department.strip() for department in request.user_departments if department.strip()
        }
        if request.filters.owner_dept and request.filters.owner_dept not in normalized_departments:
            raise ValueError("Requested owner_dept is outside the caller's department scope")
