from __future__ import annotations

import hashlib
from dataclasses import dataclass

from openai import APIError, APITimeoutError, AsyncAzureOpenAI

from app.circuit_breaker import CircuitBreaker
from app.config import Settings
from app.metrics import (
    EMBEDDING_BATCHES_TOTAL,
    EMBEDDING_ESTIMATED_COST_USD_TOTAL,
    EMBEDDING_TOKEN_ESTIMATE_TOTAL,
    EMBEDDING_VECTORS_TOTAL,
)
from app.retry import retry_async
from app.schemas import EmbeddingSummary


@dataclass
class EmbeddingBatchResult:
    vectors: list[list[float]]
    provider: str
    model: str
    version: str
    dimensions: int
    multilingual: bool

    def summary(self, chunk_count: int) -> EmbeddingSummary:
        return EmbeddingSummary(
            provider=self.provider,
            model=self.model,
            version=self.version,
            chunk_count=chunk_count,
            dimensions=self.dimensions,
            multilingual=self.multilingual,
        )


class EmbeddingService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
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
                timeout=settings.embedding_timeout_seconds,
                max_retries=0,
            )

    async def embed_chunks(self, texts: list[str]) -> EmbeddingBatchResult:
        multilingual = self._should_use_multilingual(texts)
        return await self._embed_texts(texts, multilingual=multilingual)

    async def embed_query(self, text: str, *, multilingual: bool | None = None) -> EmbeddingBatchResult:
        chosen = self._should_use_multilingual([text]) if multilingual is None else multilingual
        return await self._embed_texts([text], multilingual=chosen)

    async def _embed_texts(self, texts: list[str], *, multilingual: bool) -> EmbeddingBatchResult:
        cleaned = [text.strip() for text in texts if text and text.strip()]
        if not cleaned:
            return EmbeddingBatchResult(
                vectors=[],
                provider="none",
                model="none",
                version=self._version(multilingual),
                dimensions=self._dimensions(multilingual),
                multilingual=multilingual,
            )

        if self._client is None:
            if not self._settings.enable_local_embedding_fallback:
                raise RuntimeError("Azure OpenAI embedding client is not configured")
            vectors = [self._local_embedding(text, self._dimensions(multilingual)) for text in cleaned]
            EMBEDDING_BATCHES_TOTAL.labels(provider="local_fallback", mode=self._mode(multilingual)).inc()
            EMBEDDING_VECTORS_TOTAL.labels(provider="local_fallback", mode=self._mode(multilingual)).inc(
                len(vectors)
            )
            EMBEDDING_TOKEN_ESTIMATE_TOTAL.labels(
                provider="local_fallback",
                mode=self._mode(multilingual),
            ).inc(self._estimate_input_tokens(cleaned))
            return EmbeddingBatchResult(
                vectors=vectors,
                provider="local_fallback",
                model=self._model(multilingual),
                version=self._version(multilingual),
                dimensions=self._dimensions(multilingual),
                multilingual=multilingual,
            )

        vectors: list[list[float]] = []
        for start in range(0, len(cleaned), self._settings.embedding_batch_size):
            batch = cleaned[start : start + self._settings.embedding_batch_size]
            response = await self._breaker.call(
                lambda: self._embed_batch_with_retry(batch, multilingual=multilingual)
            )
            vectors.extend([item.embedding for item in response.data])
            EMBEDDING_BATCHES_TOTAL.labels(provider="azure_openai", mode=self._mode(multilingual)).inc()
            EMBEDDING_TOKEN_ESTIMATE_TOTAL.labels(
                provider="azure_openai",
                mode=self._mode(multilingual),
            ).inc(self._estimate_input_tokens(batch))
        EMBEDDING_VECTORS_TOTAL.labels(provider="azure_openai", mode=self._mode(multilingual)).inc(
            len(vectors)
        )
        EMBEDDING_ESTIMATED_COST_USD_TOTAL.labels(
            provider="azure_openai",
            model=self._model(multilingual),
            mode=self._mode(multilingual),
        ).inc(
            (self._estimate_input_tokens(cleaned) / 1000.0)
            * self._settings.embedding_estimated_cost_per_1k_tokens_usd
        )
        return EmbeddingBatchResult(
            vectors=vectors,
            provider="azure_openai",
            model=self._model(multilingual),
            version=self._version(multilingual),
            dimensions=self._dimensions(multilingual),
            multilingual=multilingual,
        )

    async def _embed_batch_with_retry(self, batch: list[str], *, multilingual: bool):
        async def _request():
            return await self._client.embeddings.create(
                model=self._model(multilingual),
                input=batch,
            )

        return await retry_async(
            _request,
            attempts=self._settings.embedding_max_retries + 1,
            delay_seconds=0.3,
            retry_on=(APITimeoutError, APIError),
        )

    def _should_use_multilingual(self, texts: list[str]) -> bool:
        if not self._settings.enable_multilingual_embeddings:
            return False
        if not self._settings.azure_openai_multilingual_embedding_deployment:
            return False
        return any(any(ord(char) > 127 for char in text) for text in texts)

    def _model(self, multilingual: bool) -> str:
        if multilingual and self._settings.azure_openai_multilingual_embedding_deployment:
            return self._settings.azure_openai_multilingual_embedding_deployment
        return self._settings.azure_openai_embedding_deployment

    def _version(self, multilingual: bool) -> str:
        return (
            self._settings.multilingual_embedding_version
            if multilingual
            else self._settings.embedding_version
        )

    def _dimensions(self, multilingual: bool) -> int:
        return (
            self._settings.multilingual_embedding_dimensions
            if multilingual
            else self._settings.embedding_dimensions
        )

    def _mode(self, multilingual: bool) -> str:
        return "multilingual" if multilingual else "default"

    def _local_embedding(self, text: str, dimensions: int) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        seed = list(digest) * ((dimensions // len(digest)) + 1)
        return [round((byte / 255.0) * 2 - 1, 6) for byte in seed[:dimensions]]

    def _estimate_input_tokens(self, texts: list[str]) -> int:
        total_chars = sum(len(text) for text in texts)
        return max(1, total_chars // self._settings.approximate_chars_per_token)
