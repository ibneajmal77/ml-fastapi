from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from app.chunking import Chunker
from app.db import PostgresClient
from app.embeddings import EmbeddingService
from app.metrics import CHUNKS_CREATED_TOTAL, INGESTION_JOBS_TOTAL
from app.parsers import DocumentParser
from app.schemas import (
    ChunkingSummary,
    DocumentRecord,
    EmbeddingSummary,
    FileIngestMetadata,
    FileIngestResponse,
    IngestionJobResponse,
    SourceRecord,
    SourceRegistrationRequest,
    SourceRegistrationResponse,
)


class IngestionService:
    def __init__(
        self,
        postgres: PostgresClient,
        parser: DocumentParser,
        chunker: Chunker,
        embeddings: EmbeddingService,
        max_file_bytes: int,
    ) -> None:
        self._postgres = postgres
        self._parser = parser
        self._chunker = chunker
        self._embeddings = embeddings
        self._max_file_bytes = max_file_bytes

    async def register_source(self, request: SourceRegistrationRequest) -> SourceRegistrationResponse:
        source_id = await self._postgres.upsert_source(request)
        job_id = await self._postgres.create_job(
            tenant_id=request.tenant_id,
            status="registered",
            source_id=source_id,
            source_uri=request.source_uri,
            detail="Source registered for later indexing",
            metadata={"source_type": request.source_type},
        )
        INGESTION_JOBS_TOTAL.labels(status="registered", parser="none").inc()
        return SourceRegistrationResponse(
            job_id=job_id,
            source_id=source_id,
            status="registered",
            detail="Source registered successfully",
        )

    async def _store_parsed_document(
        self,
        *,
        source_id: UUID | None,
        tenant_id: str,
        source_type: str,
        source_uri: str | None,
        display_name: str,
        mime_type: str | None,
        sha256: str,
        parse_provider: str,
        extracted_text: str,
        extracted_metadata: dict[str, str],
        owner_dept: str | None,
        access_level: int,
        tags: list[str],
    ) -> tuple[DocumentRecord, ChunkingSummary, EmbeddingSummary]:
        document = await self._postgres.insert_document(
            source_id=source_id,
            tenant_id=tenant_id,
            source_type=source_type,
            source_uri=source_uri,
            display_name=display_name,
            mime_type=mime_type,
            sha256=sha256,
            parse_provider=parse_provider,
            extracted_text=extracted_text,
            extracted_metadata=extracted_metadata,
            owner_dept=owner_dept,
            access_level=access_level,
            tags=tags,
            embedding_version=self._embeddings.default_version,
        )
        chunking_result = self._chunker.chunk(extracted_text)
        parents_payload = [
            {
                "chunk_level": chunk.chunk_level,
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "start_char": chunk.start_char,
                "end_char": chunk.end_char,
                "strategy": chunk.strategy,
                "embedding_version": self._embeddings.default_version,
                "metadata": chunk.metadata,
            }
            for chunk in chunking_result.parents
        ]
        children_payload = [
            {
                "chunk_level": "child",
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "start_char": chunk.start_char,
                "end_char": chunk.end_char,
                "strategy": chunk.strategy,
                "embedding_version": self._embeddings.default_version,
                "metadata": chunk.metadata,
                "parent_index": chunk.parent_index,
            }
            for chunk in chunking_result.children
        ]
        inserted_parents, inserted_children = await self._postgres.insert_chunks(
            document_id=document.document_id,
            tenant_id=tenant_id,
            source_uri=source_uri,
            owner_dept=owner_dept,
            access_level=access_level,
            tags=tags,
            parents=parents_payload,
            children=children_payload,
        )
        summary = chunking_result.summary()
        all_chunks = inserted_parents + inserted_children
        embedding_result = await self._embeddings.embed_chunks([item.text for item in all_chunks])
        await self._postgres.insert_chunk_embeddings(
            document_id=document.document_id,
            tenant_id=tenant_id,
            embeddings=[
                {
                    "chunk_id": chunk.chunk_id,
                    "source_uri": source_uri,
                    "owner_dept": owner_dept,
                    "access_level": access_level,
                    "chunk_level": chunk.chunk_level,
                    "tags": tags,
                    "model_name": embedding_result.model,
                    "embedding_version": embedding_result.version,
                    "dimensions": embedding_result.dimensions,
                    "is_multilingual": embedding_result.multilingual,
                    "vector": vector,
                }
                for chunk, vector in zip(all_chunks, embedding_result.vectors, strict=False)
            ],
        )
        embedding_summary = embedding_result.summary(chunk_count=len(all_chunks))
        CHUNKS_CREATED_TOTAL.labels(level="parent", strategy=summary.strategy).inc(
            summary.parent_chunk_count
        )
        CHUNKS_CREATED_TOTAL.labels(level="child", strategy=summary.strategy).inc(
            summary.child_chunk_count
        )
        return document, summary, embedding_summary

    async def ingest_file(
        self,
        *,
        file: UploadFile,
        metadata: FileIngestMetadata,
    ) -> FileIngestResponse:
        content = await file.read()
        if len(content) > self._max_file_bytes:
            raise ValueError(f"File exceeds max size of {self._max_file_bytes} bytes")

        sha256 = hashlib.sha256(content).hexdigest()
        file_name = file.filename or "uploaded-document"
        existing = await self._postgres.get_existing_document_by_hash(
            metadata.tenant_id,
            metadata.source_uri,
            sha256,
        )
        job_id = await self._postgres.create_job(
            tenant_id=metadata.tenant_id,
            status="queued",
            detail="File queued for parsing",
            source_uri=metadata.source_uri,
            file_name=file_name,
            sha256=sha256,
            metadata={"source_type": metadata.source_type},
        )

        if existing is not None:
            await self._postgres.update_job(
                job_id,
                status="unchanged",
                detail="Document hash unchanged; skipped re-ingestion",
                document_id=existing.document_id,
                sha256=sha256,
                parser_used=existing.parse_provider,
            )
            INGESTION_JOBS_TOTAL.labels(status="unchanged", parser=existing.parse_provider).inc()
            job = await self._postgres.fetch_job(job_id)
            return FileIngestResponse(job=job, document=existing, chunking=None, embedding=None)

        await self._postgres.update_job(
            job_id,
            status="parsing",
            detail="Parsing file content",
            sha256=sha256,
        )
        try:
            parsed = await self._parser.parse(
                content=content,
                file_name=file_name,
                mime_type=file.content_type,
            )
            extracted_metadata = {
                **metadata.metadata,
                **parsed.metadata,
                "original_file_name": file_name,
                "file_extension": Path(file_name).suffix.lower(),
            }
            document, summary, embedding_summary = await self._store_parsed_document(
                source_id=None,
                tenant_id=metadata.tenant_id,
                source_type=metadata.source_type,
                source_uri=metadata.source_uri,
                display_name=file_name,
                mime_type=file.content_type,
                sha256=sha256,
                parse_provider=parsed.provider,
                extracted_text=parsed.text,
                extracted_metadata=extracted_metadata,
                owner_dept=metadata.owner_dept,
                access_level=metadata.access_level,
                tags=metadata.tags,
            )
            await self._postgres.update_job(
                job_id,
                status="completed",
                detail="Document parsed, chunked, and stored",
                document_id=document.document_id,
                sha256=sha256,
                parser_used=parsed.provider,
                metadata={
                    "chunk_strategy": summary.strategy,
                    "parent_chunk_count": str(summary.parent_chunk_count),
                    "child_chunk_count": str(summary.child_chunk_count),
                    "embedding_version": embedding_summary.version,
                    "embedding_model": embedding_summary.model,
                },
            )
            INGESTION_JOBS_TOTAL.labels(status="completed", parser=parsed.provider).inc()
        except Exception as exc:
            await self._postgres.update_job(
                job_id,
                status="failed",
                detail=f"Parsing failed: {exc}",
                sha256=sha256,
            )
            INGESTION_JOBS_TOTAL.labels(status="failed", parser="unknown").inc()
            raise

        job = await self._postgres.fetch_job(job_id)
        return FileIngestResponse(
            job=job,
            document=document,
            chunking=summary,
            embedding=embedding_summary,
        )

    async def ingest_source_content(
        self,
        *,
        source: SourceRecord,
        content: str,
        mime_type: str | None = "text/plain",
        extra_metadata: dict[str, str] | None = None,
    ) -> tuple[FileIngestResponse, bool]:
        payload = content.encode("utf-8")
        sha256 = hashlib.sha256(payload).hexdigest()
        existing = await self._postgres.get_existing_document_by_hash(
            source.tenant_id,
            source.source_uri,
            sha256,
        )
        job_id = await self._postgres.create_job(
            tenant_id=source.tenant_id,
            status="queued",
            detail="Source content queued for reindexing",
            source_id=source.source_id,
            source_uri=source.source_uri,
            file_name=source.display_name,
            sha256=sha256,
            metadata={"source_type": source.source_type, "refresh": "true"},
        )
        if existing is not None:
            await self._postgres.update_job(
                job_id,
                status="unchanged",
                detail="Source hash unchanged; skipped reindex",
                document_id=existing.document_id,
                sha256=sha256,
                parser_used=existing.parse_provider,
            )
            INGESTION_JOBS_TOTAL.labels(status="unchanged", parser=existing.parse_provider).inc()
            job = await self._postgres.fetch_job(job_id)
            return FileIngestResponse(job=job, document=existing, chunking=None, embedding=None), False

        await self._postgres.update_job(
            job_id,
            status="parsing",
            detail="Refreshing indexed source content",
            sha256=sha256,
        )
        await self._postgres.delete_documents_for_source(source.tenant_id, source.source_uri)
        try:
            document, summary, embedding_summary = await self._store_parsed_document(
                source_id=source.source_id,
                tenant_id=source.tenant_id,
                source_type=source.source_type,
                source_uri=source.source_uri,
                display_name=source.display_name,
                mime_type=mime_type or source.mime_type,
                sha256=sha256,
                parse_provider="source_refresh",
                extracted_text=content,
                extracted_metadata={**source.metadata, **(extra_metadata or {})},
                owner_dept=source.owner_dept,
                access_level=source.access_level,
                tags=source.tags,
            )
            await self._postgres.update_job(
                job_id,
                status="completed",
                detail="Source refreshed and reindexed",
                document_id=document.document_id,
                sha256=sha256,
                parser_used="source_refresh",
                metadata={
                    "chunk_strategy": summary.strategy,
                    "parent_chunk_count": str(summary.parent_chunk_count),
                    "child_chunk_count": str(summary.child_chunk_count),
                    "embedding_version": embedding_summary.version,
                    "embedding_model": embedding_summary.model,
                },
            )
            INGESTION_JOBS_TOTAL.labels(status="completed", parser="source_refresh").inc()
        except Exception as exc:
            await self._postgres.update_job(
                job_id,
                status="failed",
                detail=f"Source refresh failed: {exc}",
                sha256=sha256,
            )
            INGESTION_JOBS_TOTAL.labels(status="failed", parser="source_refresh").inc()
            raise

        job = await self._postgres.fetch_job(job_id)
        return (
            FileIngestResponse(
                job=job,
                document=document,
                chunking=summary,
                embedding=embedding_summary,
            ),
            True,
        )

    async def get_job(self, job_id: UUID) -> IngestionJobResponse | None:
        return await self._postgres.fetch_job(job_id)
