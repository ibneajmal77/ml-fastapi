from __future__ import annotations

from collections import OrderedDict
import time

from app.config import Settings
from app.db import PostgresClient
from app.metrics import CONTEXT_ASSEMBLY_LATENCY_SECONDS
from app.retrieval import RetrievalService
from app.schemas import (
    ContextAssemblyRequest,
    ContextAssemblyResponse,
    RetrievalHit,
    SourceAttribution,
)
from app.tracing import TraceManager


class ContextBuilderService:
    def __init__(
        self,
        retrieval: RetrievalService,
        postgres: PostgresClient,
        settings: Settings,
        tracer: TraceManager,
    ) -> None:
        self._retrieval = retrieval
        self._postgres = postgres
        self._settings = settings
        self._tracer = tracer

    async def assemble(self, request: ContextAssemblyRequest) -> ContextAssemblyResponse:
        start = time.perf_counter()
        with self._tracer.span(
            "context.assemble",
            input_payload={"query": request.query, "history_turns": len(request.history)},
            metadata={"tenant_id": request.tenant_id},
        ) as span:
            retrieval_request = request.retrieval.model_copy(
                update={
                    "tenant_id": request.tenant_id,
                    "user_clearance": request.user_clearance,
                    "user_departments": request.user_departments,
                    "query": request.query,
                }
            )
            retrieval_response = await self._retrieval.search(retrieval_request)
            hits = retrieval_response.hits
            hits = await self._attach_parent_context(hits, request)

            history_text, history_tokens = self._pack_history(request.history)
            context_text, citations, compressed = self._pack_context(hits)
            response = ContextAssemblyResponse(
                query=request.query,
                retrieval_mode=retrieval_response.mode,
                packed_context=context_text,
                packed_history=history_text,
                citations=citations,
                context_tokens_used=self._estimate_tokens(context_text),
                history_tokens_used=history_tokens,
                response_tokens_reserved=self._settings.response_max_tokens,
                total_budget_tokens=self._settings.context_max_tokens
                + self._settings.history_max_tokens
                + self._settings.response_max_tokens,
                compressed_chunk_count=compressed,
            )
            CONTEXT_ASSEMBLY_LATENCY_SECONDS.observe(time.perf_counter() - start)
            span.annotate(
                metadata={"citation_count": len(citations), "compressed_chunk_count": compressed},
                output={"citation_count": len(citations)},
            )
            return response

    async def _attach_parent_context(
        self,
        hits: list[RetrievalHit],
        request: ContextAssemblyRequest,
    ) -> list[RetrievalHit]:
        if not self._settings.context_parent_boost:
            return hits

        child_parent_ids = [hit.metadata.get("parent_chunk_id") for hit in hits if hit.chunk_level == "child"]
        parent_ids = [item for item in child_parent_ids if item]
        if not parent_ids:
            return hits

        parent_rows = await self._postgres.fetch_chunks_by_ids(
            tenant_id=request.tenant_id,
            user_clearance=request.user_clearance,
            user_departments=request.user_departments,
            chunk_ids=parent_ids,
        )
        seen = {str(hit.chunk_id) for hit in hits}
        ordered_hits = list(hits)
        for row in parent_rows:
            if str(row["chunk_id"]) in seen:
                continue
            ordered_hits.append(RetrievalHit(**row))
            seen.add(str(row["chunk_id"]))
        return ordered_hits

    def _pack_history(self, history) -> tuple[str, int]:
        if not history or self._settings.history_max_tokens <= 0:
            return "", 0
        segments: list[str] = []
        used = 0
        for turn in reversed(history):
            rendered = f"{turn.role.upper()}: {turn.content.strip()}"
            tokens = self._estimate_tokens(rendered)
            if used + tokens > self._settings.history_max_tokens:
                continue
            segments.append(rendered)
            used += tokens
        segments.reverse()
        return "\n".join(segments), used

    def _pack_context(self, hits: list[RetrievalHit]) -> tuple[str, list[SourceAttribution], int]:
        remaining = self._settings.context_max_tokens
        blocks: list[str] = []
        citations: list[SourceAttribution] = []
        compressed_count = 0
        deduped_hits = OrderedDict((str(hit.chunk_id), hit) for hit in hits)
        for index, hit in enumerate(deduped_hits.values(), start=1):
            citation_id = f"C{index}"
            text = hit.text.strip()
            compressed = False
            if self._estimate_tokens(text) > self._estimate_tokens_from_chars(self._settings.compression_target_chars):
                text = self._compress_text(text)
                compressed = True
                compressed_count += 1
            block = (
                f"[{citation_id}] source={hit.source_uri or 'unknown'} "
                f"dept={hit.owner_dept or 'unknown'} level={hit.chunk_level}\n{text}"
            )
            block_tokens = self._estimate_tokens(block)
            if block_tokens > remaining:
                continue
            blocks.append(block)
            citations.append(
                SourceAttribution(
                    citation_id=citation_id,
                    chunk_id=hit.chunk_id,
                    document_id=hit.document_id,
                    source_uri=hit.source_uri,
                    owner_dept=hit.owner_dept,
                    chunk_level=hit.chunk_level,
                )
            )
            remaining -= block_tokens
            if remaining <= 0:
                break
        return "\n\n".join(blocks), citations, compressed_count

    def _compress_text(self, text: str) -> str:
        paragraphs = [item.strip() for item in text.split("\n") if item.strip()]
        if not paragraphs:
            return text[: self._settings.compression_target_chars]
        joined = " ".join(paragraphs)
        target = self._settings.compression_target_chars
        if len(joined) <= target:
            return joined
        head = joined[: int(target * 0.7)].rsplit(" ", 1)[0]
        tail = joined[-int(target * 0.2) :].split(" ", 1)[-1]
        return f"{head} ... {tail}"

    def _estimate_tokens(self, text: str) -> int:
        return self._estimate_tokens_from_chars(len(text))

    def _estimate_tokens_from_chars(self, chars: int) -> int:
        return max(1, chars // self._settings.approximate_chars_per_token)
