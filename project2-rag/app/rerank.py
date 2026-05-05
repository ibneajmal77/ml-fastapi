from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass

import cohere

from app.cache import RedisClient
from app.config import Settings
from app.metrics import (
    CACHE_OPERATIONS_TOTAL,
    RERANK_ESTIMATED_COST_USD_TOTAL,
    RERANK_LATENCY_SECONDS,
    RERANK_REQUESTS_TOTAL,
)
from app.retry import retry_async
from app.schemas import RetrievalHit, RerankSummary
from app.tracing import TraceManager


@dataclass
class RerankResult:
    hits: list[RetrievalHit]
    summary: RerankSummary


class RerankerService:
    def __init__(self, settings: Settings, tracer: TraceManager, cache: RedisClient) -> None:
        self._settings = settings
        self._tracer = tracer
        self._cache = cache
        self._client = cohere.AsyncClientV2(api_key=settings.cohere_api_key) if settings.cohere_api_key else None

    async def rerank(self, *, query: str, hits: list[RetrievalHit], top_n: int) -> RerankResult:
        candidate_count = len(hits)
        if not self._settings.enable_reranker or candidate_count == 0:
            return RerankResult(
                hits=hits[:top_n],
                summary=RerankSummary(
                    applied=False,
                    provider="disabled",
                    candidate_count=candidate_count,
                    returned_count=min(len(hits), top_n),
                    fallback_used=False,
                ),
            )

        cache_key = self._cache.make_key(
            "rerank",
            {
                "query": query,
                "top_n": top_n,
                "model": self._settings.cohere_rerank_model,
                "candidate_ids": [str(hit.chunk_id) for hit in hits],
                "candidate_text_hashes": [
                    hashlib.sha256(hit.text.encode("utf-8")).hexdigest() for hit in hits
                ],
            },
        )
        if self._settings.enable_rerank_cache:
            cached = await self._cache.get_json(cache_key)
            if isinstance(cached, dict):
                CACHE_OPERATIONS_TOTAL.labels(cache_name="rerank", outcome="hit").inc()
                return self._hydrate_cached_result(hits, cached, candidate_count)
            CACHE_OPERATIONS_TOTAL.labels(cache_name="rerank", outcome="miss").inc()

        if self._client is None:
            return self._fallback(hits, top_n, candidate_count, provider="fallback")

        documents = [hit.text for hit in hits]
        start = time.perf_counter()
        with self._tracer.span(
            "retrieval.rerank",
            input_payload={"query": query[:200], "candidate_count": candidate_count, "top_n": top_n},
            metadata={"provider": "cohere"},
        ) as span:
            try:
                response = await retry_async(
                    lambda: self._client.rerank(
                        model=self._settings.cohere_rerank_model,
                        query=query,
                        documents=documents,
                        top_n=min(top_n, len(documents)),
                    ),
                    attempts=self._settings.rerank_max_retries + 1,
                    delay_seconds=0.3,
                    retry_on=(Exception,),
                )
                latency_seconds = time.perf_counter() - start
                RERANK_REQUESTS_TOTAL.labels(provider="cohere", outcome="success").inc()
                RERANK_LATENCY_SECONDS.labels(provider="cohere").observe(latency_seconds)
                RERANK_ESTIMATED_COST_USD_TOTAL.labels(
                    provider="cohere",
                    model=self._settings.cohere_rerank_model,
                ).inc(self._settings.rerank_estimated_cost_per_request_usd)

                reranked_hits: list[RetrievalHit] = []
                for result in response.results:
                    original = hits[result.index]
                    reranked_hits.append(original.model_copy(update={"rerank_score": float(result.relevance_score)}))
                span.annotate(
                    metadata={"returned_count": len(reranked_hits), "fallback_used": False},
                    output={"returned_count": len(reranked_hits)},
                )
                if self._settings.enable_rerank_cache:
                    await self._cache.set_json(
                        cache_key,
                        {
                            "ordered_chunk_ids": [str(hit.chunk_id) for hit in reranked_hits],
                            "scores": [hit.rerank_score for hit in reranked_hits],
                            "summary": {
                                "provider": "cohere",
                                "model": self._settings.cohere_rerank_model,
                                "returned_count": len(reranked_hits),
                            },
                        },
                        ttl_seconds=self._settings.rerank_cache_ttl_seconds,
                    )
                    CACHE_OPERATIONS_TOTAL.labels(cache_name="rerank", outcome="write").inc()
                return RerankResult(
                    hits=reranked_hits,
                    summary=RerankSummary(
                        applied=True,
                        provider="cohere",
                        model=self._settings.cohere_rerank_model,
                        candidate_count=candidate_count,
                        returned_count=len(reranked_hits),
                        fallback_used=False,
                        cache_hit=False,
                        latency_ms=round(latency_seconds * 1000.0, 2),
                        estimated_cost_usd=self._settings.rerank_estimated_cost_per_request_usd,
                    ),
                )
            except Exception:
                RERANK_REQUESTS_TOTAL.labels(provider="cohere", outcome="fallback").inc()
                latency_seconds = time.perf_counter() - start
                RERANK_LATENCY_SECONDS.labels(provider="cohere").observe(latency_seconds)
                span.annotate(metadata={"fallback_used": True})
                return self._fallback(hits, top_n, candidate_count, provider="cohere")

    def _fallback(
        self,
        hits: list[RetrievalHit],
        top_n: int,
        candidate_count: int,
        *,
        provider: str,
    ) -> RerankResult:
        returned = hits[:top_n]
        return RerankResult(
            hits=returned,
            summary=RerankSummary(
                applied=True,
                provider=provider,
                model=self._settings.cohere_rerank_model if provider == "cohere" else None,
                candidate_count=candidate_count,
                returned_count=len(returned),
                fallback_used=True,
                cache_hit=False,
                estimated_cost_usd=0.0,
            ),
        )

    def _hydrate_cached_result(
        self,
        hits: list[RetrievalHit],
        cached: dict,
        candidate_count: int,
    ) -> RerankResult:
        hit_map = {str(hit.chunk_id): hit for hit in hits}
        reranked_hits: list[RetrievalHit] = []
        ordered_ids = cached.get("ordered_chunk_ids", [])
        scores = cached.get("scores", [])
        for chunk_id, score in zip(ordered_ids, scores, strict=False):
            original = hit_map.get(chunk_id)
            if original is None:
                continue
            reranked_hits.append(original.model_copy(update={"rerank_score": score}))
        summary = cached.get("summary", {})
        return RerankResult(
            hits=reranked_hits,
            summary=RerankSummary(
                applied=True,
                provider=summary.get("provider", "cohere"),
                model=summary.get("model"),
                candidate_count=candidate_count,
                returned_count=len(reranked_hits),
                fallback_used=False,
                cache_hit=True,
                estimated_cost_usd=0.0,
            ),
        )
