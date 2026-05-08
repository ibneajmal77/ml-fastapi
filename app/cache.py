import hashlib
import json
import re
from dataclasses import dataclass
from math import sqrt

try:
    import numpy as np
except ImportError:  # pragma: no cover - production installs scikit-learn, which brings numpy.
    np = None

from redis.asyncio import Redis

from app.schemas import CacheEntry
from app.versioning import namespaced_key


@dataclass(slots=True)
class CacheMatch:
    entry: CacheEntry
    similarity: float


class SemanticCache:
    def __init__(
        self,
        redis_client: Redis,
        ttl_seconds: int,
        similarity_threshold: float,
        corpus_version: str,
        max_candidates: int,
    ) -> None:
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds
        self.similarity_threshold = similarity_threshold
        self.corpus_version = corpus_version
        self.max_candidates = max_candidates

    def should_cache(self, route: str, tool_results: list[dict], estimated_cost_usd: float) -> bool:
        if route == "structured_extraction":
            return False
        if tool_results:
            return False
        if estimated_cost_usd <= 0:
            return False
        return True

    def _scope_key(
        self,
        tenant_id: str,
        user_id: str,
        route: str,
        model: str,
        prompt_version: str,
        prompt_variant: str,
    ) -> str:
        return namespaced_key(
            "scache",
            tenant_id,
            user_id,
            route,
            model,
            prompt_version,
            prompt_variant,
            self.corpus_version,
        )

    def _normalize(self, text: str) -> str:
        lowered = text.lower()
        lowered = re.sub(r"\s+", " ", lowered)
        lowered = re.sub(r"[^a-z0-9 ]", "", lowered)
        return lowered.strip()

    def _query_hash(self, normalized_query: str) -> str:
        return hashlib.sha256(normalized_query.encode("utf-8")).hexdigest()[:16]

    def _cosine_similarity(self, left: list[float], right: list[float]) -> float:
        if np is not None and len(left) == len(right):
            left_vector = np.asarray(left, dtype=float)
            right_vector = np.asarray(right, dtype=float)
            denominator = float(np.linalg.norm(left_vector) * np.linalg.norm(right_vector))
            if denominator == 0:
                return 0.0
            return float(np.dot(left_vector, right_vector)) / denominator

        numerator = sum(a * b for a, b in zip(left, right, strict=False))
        left_norm = sqrt(sum(a * a for a in left))
        right_norm = sqrt(sum(b * b for b in right))
        if left_norm == 0 or right_norm == 0:
            return 0.0
        return numerator / (left_norm * right_norm)

    async def lookup(
        self,
        tenant_id: str,
        user_id: str,
        route: str,
        model: str,
        prompt_version: str,
        prompt_variant: str,
        query: str,
        query_embedding: list[float] | None = None,
    ) -> CacheMatch | None:
        normalized = self._normalize(query)
        scope_key = self._scope_key(
            tenant_id,
            user_id,
            route,
            model,
            prompt_version,
            prompt_variant,
        )
        candidates = await self.redis.hgetall(scope_key)
        best_match: CacheMatch | None = None
        candidate_values = list(candidates.values())[: self.max_candidates]
        for raw in candidate_values:
            payload = json.loads(raw)
            entry = CacheEntry.model_validate(payload["entry"])
            if entry.corpus_version != self.corpus_version:
                continue
            cached_embedding = payload.get("embedding")
            if query_embedding and cached_embedding:
                similarity = self._cosine_similarity(query_embedding, cached_embedding)
            else:
                similarity = 1.0 if normalized == payload["normalized_query"] else 0.0
            if similarity < self.similarity_threshold:
                continue
            if not self.should_cache(entry.route, entry.tool_results, entry.estimated_cost_usd):
                continue
            if best_match is None or similarity > best_match.similarity:
                best_match = CacheMatch(entry=entry, similarity=similarity)
        return best_match

    async def store(
        self,
        tenant_id: str,
        user_id: str,
        route: str,
        model: str,
        prompt_version: str,
        prompt_variant: str,
        query: str,
        entry: CacheEntry,
        query_embedding: list[float] | None = None,
    ) -> None:
        normalized = self._normalize(query)
        scope_key = self._scope_key(
            tenant_id,
            user_id,
            route,
            model,
            prompt_version,
            prompt_variant,
        )
        cache_key = self._query_hash(normalized)
        payload = json.dumps(
            {
                "normalized_query": normalized,
                "entry": entry.model_dump(),
                "embedding": query_embedding or [],
            }
        )
        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.hset(scope_key, cache_key, payload)
            await pipe.expire(scope_key, self.ttl_seconds)
            await pipe.execute()
