from __future__ import annotations

import asyncio
from contextlib import suppress

from app.cache import RedisClient
from app.db import PostgresClient
from app.ingestion import IngestionService
from app.metrics import CACHE_OPERATIONS_TOTAL
from app.metrics import REINDEX_RUNS_TOTAL
from app.schemas import ReindexRequest, ReindexRunResponse, SourceRecord, SourceSyncRequest


class FreshnessService:
    def __init__(
        self,
        postgres: PostgresClient,
        ingestion: IngestionService,
        cache: RedisClient,
        *,
        source_recheck_interval_minutes: int,
        full_reindex_interval_hours: int,
    ) -> None:
        self._postgres = postgres
        self._ingestion = ingestion
        self._cache = cache
        self._source_recheck_interval_minutes = source_recheck_interval_minutes
        self._full_reindex_interval_hours = full_reindex_interval_hours

    async def sync_source(self, request: SourceSyncRequest) -> ReindexRunResponse:
        source_row = await self._postgres.fetch_source(request.source_id, request.tenant_id)
        if source_row is None:
            raise ValueError("Source not found")
        source = SourceRecord.model_validate(source_row)

        if request.deleted:
            run_id = await self._postgres.create_reindex_run(
                tenant_id=request.tenant_id,
                source_id=request.source_id,
                mode="delete_cleanup",
                status="running",
                detail="Deleting source documents from the index",
            )
            try:
                deleted_count = await self._postgres.delete_documents_for_source(
                    request.tenant_id,
                    source.source_uri,
                )
                await self._postgres.mark_source_state(
                    source.source_id,
                    status="deleted",
                    deleted=True,
                )
                await self._invalidate_search_caches()
                await self._postgres.update_reindex_run(
                    run_id,
                    status="completed",
                    detail=f"Deleted {deleted_count} documents for source cleanup",
                )
                REINDEX_RUNS_TOTAL.labels(mode="delete_cleanup", status="completed").inc()
            except Exception as exc:
                await self._postgres.update_reindex_run(
                    run_id,
                    status="failed",
                    detail=f"Delete cleanup failed: {exc}",
                )
                REINDEX_RUNS_TOTAL.labels(mode="delete_cleanup", status="failed").inc()
                raise
            return await self._fetch_run(run_id)

        if not request.content:
            raise ValueError("Source sync content is required unless deleted=true")

        run_id = await self._postgres.create_reindex_run(
            tenant_id=request.tenant_id,
            source_id=request.source_id,
            mode="incremental",
            status="running",
            detail="Refreshing source content",
        )
        try:
            response, changed = await self._ingestion.ingest_source_content(
                source=source,
                content=request.content,
                mime_type=request.mime_type or source.mime_type,
                extra_metadata=request.metadata,
            )
            await self._postgres.mark_source_state(
                source.source_id,
                status="indexed",
                last_seen_sha256=response.job.sha256,
                next_check_at_minutes=self._source_recheck_interval_minutes,
            )
            if changed:
                await self._invalidate_search_caches()
            detail = (
                "Source content changed and was reindexed"
                if changed
                else "Source content unchanged; index left intact"
            )
            await self._postgres.update_reindex_run(
                run_id,
                status="completed",
                detail=detail,
            )
            REINDEX_RUNS_TOTAL.labels(mode="incremental", status="completed").inc()
        except Exception as exc:
            await self._postgres.mark_source_state(source.source_id, status="failed")
            await self._postgres.update_reindex_run(
                run_id,
                status="failed",
                detail=f"Incremental reindex failed: {exc}",
            )
            REINDEX_RUNS_TOTAL.labels(mode="incremental", status="failed").inc()
            raise
        return await self._fetch_run(run_id)

    async def queue_reindex(self, request: ReindexRequest) -> ReindexRunResponse:
        if request.full_reindex:
            run_id = await self._postgres.create_reindex_run(
                tenant_id=request.tenant_id,
                mode="full",
                status="running",
                detail="Queueing full source reindex",
            )
            try:
                sources = await self._postgres.list_active_sources(request.tenant_id)
                for source in sources:
                    await self._postgres.mark_source_state(
                        source["source_id"],
                        status="stale",
                        next_check_at_minutes=0,
                    )
                await self._invalidate_search_caches()
                await self._postgres.update_reindex_run(
                    run_id,
                    status="completed",
                    detail=f"Marked {len(sources)} sources for full reindex",
                )
                REINDEX_RUNS_TOTAL.labels(mode="full", status="completed").inc()
            except Exception as exc:
                await self._postgres.update_reindex_run(
                    run_id,
                    status="failed",
                    detail=f"Full reindex queue failed: {exc}",
                )
                REINDEX_RUNS_TOTAL.labels(mode="full", status="failed").inc()
                raise
            return await self._fetch_run(run_id)

        if request.source_id is None:
            raise ValueError("source_id is required when full_reindex is false")

        source_row = await self._postgres.fetch_source(request.source_id, request.tenant_id)
        if source_row is None:
            raise ValueError("Source not found")

        run_id = await self._postgres.create_reindex_run(
            tenant_id=request.tenant_id,
            source_id=request.source_id,
            mode="incremental",
            status="running",
            detail="Queueing source for reindex",
        )
        try:
            await self._postgres.mark_source_state(
                request.source_id,
                status="stale",
                next_check_at_minutes=0,
            )
            await self._invalidate_search_caches()
            await self._postgres.update_reindex_run(
                run_id,
                status="completed",
                detail="Source marked stale for incremental reindex",
            )
            REINDEX_RUNS_TOTAL.labels(mode="incremental", status="completed").inc()
        except Exception as exc:
            await self._postgres.update_reindex_run(
                run_id,
                status="failed",
                detail=f"Queue incremental reindex failed: {exc}",
            )
            REINDEX_RUNS_TOTAL.labels(mode="incremental", status="failed").inc()
            raise
        return await self._fetch_run(run_id)

    async def process_due_sources(self) -> int:
        await self._mark_sources_due_for_full_reindex()
        due_sources = await self._postgres.list_sources_due_for_reindex()
        processed = 0
        for row in due_sources:
            source = SourceRecord.model_validate(row)
            inline_content = source.metadata.get("inline_content")
            if not inline_content:
                continue
            await self.sync_source(
                SourceSyncRequest(
                    source_id=source.source_id,
                    tenant_id=source.tenant_id,
                    content=inline_content,
                    mime_type=source.mime_type or "text/plain",
                    metadata={},
                )
            )
            processed += 1
        return processed

    async def _mark_sources_due_for_full_reindex(self) -> None:
        overdue_sources = await self._postgres.list_sources_for_full_reindex(
            self._full_reindex_interval_hours
        )
        for source in overdue_sources:
            await self._postgres.mark_source_state(
                source["source_id"],
                status="stale",
                next_check_at_minutes=0,
            )

    async def _fetch_run(self, run_id) -> ReindexRunResponse:
        row = await self._postgres.fetch_reindex_run(run_id)
        if row is None:
            raise ValueError("Reindex run not found after update")
        return ReindexRunResponse.model_validate(row)

    async def _invalidate_search_caches(self) -> None:
        deleted_retrieval = await self._cache.delete_by_prefix(
            f"{self._cache.namespace_prefix}:retrieval:"
        )
        deleted_rerank = await self._cache.delete_by_prefix(
            f"{self._cache.namespace_prefix}:rerank:"
        )
        CACHE_OPERATIONS_TOTAL.labels(cache_name="retrieval", outcome="invalidate").inc(
            deleted_retrieval
        )
        CACHE_OPERATIONS_TOTAL.labels(cache_name="rerank", outcome="invalidate").inc(
            deleted_rerank
        )


class BackgroundIndexWorker:
    def __init__(self, freshness: FreshnessService, poll_seconds: float) -> None:
        self._freshness = freshness
        self._poll_seconds = poll_seconds
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    def start(self) -> None:
        if self._task is not None:
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="background-index-worker")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stop.set()
        self._task.cancel()
        with suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                await self._freshness.process_due_sources()
            except Exception:
                pass
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._poll_seconds)
            except asyncio.TimeoutError:
                continue
