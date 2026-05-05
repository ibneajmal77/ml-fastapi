from __future__ import annotations

import re

from openai import APIError, APITimeoutError, AsyncAzureOpenAI

from app.circuit_breaker import CircuitBreaker
from app.config import Settings
from app.retry import retry_async


class QueryExpansionService:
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
                timeout=settings.request_timeout_seconds,
                max_retries=0,
            )

    async def multi_query(self, query: str) -> list[str]:
        if not self._settings.enable_multi_query_retrieval:
            return [query]
        if self._client is None:
            return self._heuristic_multi_query(query)

        async def _request():
            return await self._client.chat.completions.create(
                model=self._settings.azure_openai_chat_deployment,
                temperature=0.2,
                messages=[
                    {
                        "role": "system",
                        "content": "Generate concise retrieval query variations, one per line.",
                    },
                    {
                        "role": "user",
                        "content": f"Original query: {query}\nGenerate {self._settings.multi_query_count} variations.",
                    },
                ],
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
            content = response.choices[0].message.content or ""
            lines = [line.strip("- ").strip() for line in content.splitlines() if line.strip()]
            return self._dedupe_queries([query, *lines])[: self._settings.multi_query_count]
        except Exception:
            return self._heuristic_multi_query(query)

    async def hyde_document(self, query: str) -> str:
        if not self._settings.enable_hyde_retrieval:
            return query
        if self._client is None:
            return self._heuristic_hyde(query)

        async def _request():
            return await self._client.chat.completions.create(
                model=self._settings.azure_openai_chat_deployment,
                temperature=0.3,
                messages=[
                    {
                        "role": "system",
                        "content": "Write a short hypothetical enterprise knowledge-base passage relevant to the query.",
                    },
                    {"role": "user", "content": query},
                ],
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
            return content[: self._settings.hyde_max_chars] if content else self._heuristic_hyde(query)
        except Exception:
            return self._heuristic_hyde(query)

    def _heuristic_multi_query(self, query: str) -> list[str]:
        variants = [
            query.strip(),
            f"{query.strip()} policy guidance",
            f"{query.strip()} procedure requirements",
            f"{query.strip()} internal documentation",
        ]
        return self._dedupe_queries(variants)[: self._settings.multi_query_count]

    def _heuristic_hyde(self, query: str) -> str:
        normalized = re.sub(r"\s+", " ", query).strip()
        return (
            "This document likely explains the enterprise policy, required steps, definitions, "
            f"and exceptions related to: {normalized}."
        )[: self._settings.hyde_max_chars]

    @staticmethod
    def _dedupe_queries(items: list[str]) -> list[str]:
        seen: set[str] = set()
        output: list[str] = []
        for item in items:
            normalized = item.strip()
            key = normalized.lower()
            if normalized and key not in seen:
                seen.add(key)
                output.append(normalized)
        return output
