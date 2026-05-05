from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx

from app.circuit_breaker import CircuitBreaker
from app.config import Settings

LOGGER = logging.getLogger(__name__)


@dataclass
class ParsedDocument:
    text: str
    metadata: dict[str, str]
    provider: str


class ParserError(RuntimeError):
    pass


class DocumentParser:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._breaker = CircuitBreaker(
            failure_threshold=settings.circuit_breaker_failure_threshold,
            reset_seconds=settings.circuit_breaker_reset_seconds,
        )

    async def parse(self, *, content: bytes, file_name: str, mime_type: str | None) -> ParsedDocument:
        if self._should_use_docintel(file_name, mime_type):
            try:
                return await self._breaker.call(
                    lambda: self._parse_with_docintel(
                        content=content, file_name=file_name, mime_type=mime_type
                    )
                )
            except Exception as exc:
                LOGGER.warning("docintel_fallback_failed: %s", exc)
        if self._settings.enable_unstructured_api and self._settings.unstructured_api_url:
            try:
                return await self._breaker.call(
                    lambda: self._parse_with_unstructured(
                        content=content, file_name=file_name, mime_type=mime_type
                    )
                )
            except Exception as exc:
                LOGGER.warning("unstructured_parse_failed: %s", exc)
        return self._parse_locally(content=content, file_name=file_name, mime_type=mime_type)

    def _should_use_docintel(self, file_name: str, mime_type: str | None) -> bool:
        if not self._settings.enable_azure_docintel or not self._settings.azure_docintel_endpoint:
            return False
        lowered = file_name.lower()
        return lowered.endswith(".pdf") or (
            mime_type is not None and ("pdf" in mime_type or "officedocument" in mime_type)
        )

    async def _parse_with_unstructured(
        self, *, content: bytes, file_name: str, mime_type: str | None
    ) -> ParsedDocument:
        headers = {}
        if self._settings.unstructured_api_key:
            headers["Authorization"] = f"Bearer {self._settings.unstructured_api_key}"
        files = {"files": (file_name, content, mime_type or "application/octet-stream")}
        data = {"strategy": "fast"}
        async with httpx.AsyncClient(timeout=self._settings.request_timeout_seconds) as client:
            response = await client.post(
                self._settings.unstructured_api_url,
                headers=headers,
                files=files,
                data=data,
            )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list):
            raise ParserError("Unexpected unstructured payload")
        text = "\n".join(str(item.get("text", "")).strip() for item in payload if item.get("text"))
        return ParsedDocument(
            text=text.strip(),
            metadata={
                "parser_mode": "unstructured",
                "element_count": str(len(payload)),
            },
            provider="unstructured",
        )

    async def _parse_with_docintel(
        self, *, content: bytes, file_name: str, mime_type: str | None
    ) -> ParsedDocument:
        endpoint = self._settings.azure_docintel_endpoint.rstrip("/")
        url = f"{endpoint}/documentintelligence/documentModels/prebuilt-layout:analyze?api-version=2024-11-30"
        headers = {
            "Ocp-Apim-Subscription-Key": self._settings.azure_docintel_api_key,
            "Content-Type": mime_type or "application/octet-stream",
        }
        async with httpx.AsyncClient(timeout=self._settings.request_timeout_seconds) as client:
            start_response = await client.post(url, headers=headers, content=content)
            start_response.raise_for_status()
            operation_location = start_response.headers.get("operation-location")
            if not operation_location:
                raise ParserError("Missing operation-location from Azure Document Intelligence")
            poll_response = await client.get(
                operation_location,
                headers={"Ocp-Apim-Subscription-Key": self._settings.azure_docintel_api_key},
            )
            poll_response.raise_for_status()
        payload = poll_response.json()
        result = payload.get("analyzeResult", {})
        content_text = str(result.get("content", "")).strip()
        pages = result.get("pages", [])
        tables = result.get("tables", [])
        if not content_text:
            raise ParserError("Azure Document Intelligence returned empty content")
        return ParsedDocument(
            text=content_text,
            metadata={
                "parser_mode": "azure_docintel",
                "page_count": str(len(pages)),
                "table_count": str(len(tables)),
            },
            provider="azure_docintel",
        )

    def _parse_locally(self, *, content: bytes, file_name: str, mime_type: str | None) -> ParsedDocument:
        decoded = content.decode("utf-8", errors="ignore")
        normalized = re.sub(r"\s+\n", "\n", decoded)
        normalized = re.sub(r"\n{3,}", "\n\n", normalized)
        return ParsedDocument(
            text=normalized.strip(),
            metadata={
                "parser_mode": "local_fallback",
                "file_name": file_name,
                "mime_type": mime_type or "",
            },
            provider="local_fallback",
        )
