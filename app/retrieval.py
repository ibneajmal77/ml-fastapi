import json
from math import sqrt

from redis.asyncio import Redis

from app.schemas import DocumentChunk, RetrievalResult
from app.versioning import namespaced_key


class RetrievalIndex:
    def __init__(self, redis_client: Redis, corpus_version: str) -> None:
        self.redis = redis_client
        self.corpus_version = corpus_version

    def _doc_key(self, tenant_id: str) -> str:
        return namespaced_key("retrieval", self.corpus_version, tenant_id)

    def _chunk_key(self, tenant_id: str, chunk_id: str) -> str:
        return namespaced_key("retrievalchunk", self.corpus_version, tenant_id, chunk_id)

    def _bucket_key(self, tenant_id: str, bucket: str) -> str:
        return namespaced_key("retrievalbucket", self.corpus_version, tenant_id, bucket)

    @staticmethod
    def _bucket_for_embedding(embedding: list[float], bits: int = 12) -> str:
        if not embedding:
            return "empty"
        prefix = embedding[:bits]
        return "".join("1" if value >= 0 else "0" for value in prefix)

    @staticmethod
    def _cosine_similarity(left: list[float], right: list[float]) -> float:
        numerator = sum(a * b for a, b in zip(left, right, strict=False))
        left_norm = sqrt(sum(a * a for a in left))
        right_norm = sqrt(sum(b * b for b in right))
        if left_norm == 0 or right_norm == 0:
            return 0.0
        return numerator / (left_norm * right_norm)

    async def add_chunks(
        self,
        tenant_id: str,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        key = self._doc_key(tenant_id)
        chunk_ids: list[str] = []
        for chunk, embedding in zip(chunks, embeddings, strict=False):
            chunk_ids.append(chunk.chunk_id)
            payload = json.dumps({"chunk": chunk.model_dump(), "embedding": embedding})
            await self.redis.set(self._chunk_key(tenant_id, chunk.chunk_id), payload)
            await self.redis.sadd(self._bucket_key(tenant_id, self._bucket_for_embedding(embedding)), chunk.chunk_id)
        if not chunk_ids:
            return
        await self.redis.sadd(key, *chunk_ids)

    async def search(
        self,
        tenant_id: str,
        query_embedding: list[float],
        principal_id: str | None = None,
        top_k: int = 3,
    ) -> list[RetrievalResult]:
        candidate_ids = await self.redis.smembers(self._bucket_key(tenant_id, self._bucket_for_embedding(query_embedding)))
        if not candidate_ids:
            candidate_ids = await self.redis.smembers(self._doc_key(tenant_id))
        scored: list[RetrievalResult] = []
        for chunk_id in list(candidate_ids)[: max(top_k * 20, 50)]:
            raw = await self.redis.get(self._chunk_key(tenant_id, chunk_id))
            if raw is None:
                continue
            payload = json.loads(raw)
            chunk = DocumentChunk.model_validate(payload["chunk"])
            if chunk.allowed_principals and principal_id not in chunk.allowed_principals:
                continue
            score = self._cosine_similarity(query_embedding, payload["embedding"])
            scored.append(
                RetrievalResult(
                    document_id=chunk.document_id,
                    chunk_id=chunk.chunk_id,
                    title=chunk.title,
                    content=chunk.content,
                    score=score,
                    source=chunk.source,
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    async def invalidate(self, tenant_id: str) -> None:
        all_chunk_ids = await self.redis.smembers(self._doc_key(tenant_id))
        if all_chunk_ids:
            chunk_keys = [self._chunk_key(tenant_id, chunk_id) for chunk_id in all_chunk_ids]
            await self.redis.delete(*chunk_keys)
        async for key in self.redis.scan_iter(match=f"{namespaced_key('retrievalbucket', self.corpus_version, tenant_id)}*"):
            await self.redis.delete(key)
        await self.redis.delete(self._doc_key(tenant_id))
