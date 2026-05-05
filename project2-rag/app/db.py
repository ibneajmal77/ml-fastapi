from __future__ import annotations

import json
from uuid import UUID

import asyncpg

from app.config import Settings
from app.schemas import ChunkRecord, DocumentRecord, IngestionJobResponse, SourceRegistrationRequest


class PostgresClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self._pool = await asyncpg.create_pool(
            dsn=self._settings.postgres_dsn,
            command_timeout=self._settings.postgres_connect_timeout_seconds,
            server_settings={
                "statement_timeout": str(self._settings.postgres_statement_timeout_ms),
            },
            min_size=1,
            max_size=5,
        )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    async def init_schema(self) -> None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            await connection.execute(
                """
                create extension if not exists pgcrypto;
                create extension if not exists vector;

                create table if not exists schema_migrations (
                    version text primary key,
                    description text not null,
                    applied_at timestamptz not null default now()
                );

                create table if not exists document_sources (
                    source_id uuid primary key default gen_random_uuid(),
                    tenant_id text not null,
                    source_type text not null,
                    source_uri text not null,
                    display_name text not null,
                    mime_type text,
                    owner_dept text,
                    access_level integer not null,
                    tags jsonb not null default '[]'::jsonb,
                    metadata jsonb not null default '{}'::jsonb,
                    last_seen_sha256 text,
                    status text not null default 'pending',
                    last_indexed_at timestamptz,
                    next_check_at timestamptz,
                    deleted_at timestamptz,
                    created_at timestamptz not null default now(),
                    updated_at timestamptz not null default now()
                );

                create unique index if not exists document_sources_tenant_uri_idx
                    on document_sources (tenant_id, source_uri);
                create index if not exists document_sources_status_idx
                    on document_sources (tenant_id, status, next_check_at);

                create table if not exists documents (
                    document_id uuid primary key default gen_random_uuid(),
                    source_id uuid references document_sources(source_id) on delete set null,
                    tenant_id text not null,
                    source_type text not null,
                    source_uri text,
                    display_name text not null,
                    mime_type text,
                    sha256 text not null,
                    parse_provider text not null,
                    embedding_version text,
                    extracted_text text not null,
                    extracted_metadata jsonb not null default '{}'::jsonb,
                    owner_dept text,
                    access_level integer not null,
                    tags jsonb not null default '[]'::jsonb,
                    created_at timestamptz not null default now(),
                    updated_at timestamptz not null default now()
                );

                create index if not exists documents_tenant_source_idx
                    on documents (tenant_id, source_uri);
                create index if not exists documents_access_filter_idx
                    on documents (tenant_id, access_level, owner_dept, created_at desc);
                create index if not exists documents_tags_gin_idx
                    on documents using gin (tags jsonb_path_ops);
                create index if not exists documents_metadata_gin_idx
                    on documents using gin (extracted_metadata jsonb_path_ops);

                create table if not exists ingestion_jobs (
                    job_id uuid primary key default gen_random_uuid(),
                    tenant_id text not null,
                    status text not null,
                    source_id uuid references document_sources(source_id) on delete set null,
                    document_id uuid references documents(document_id) on delete set null,
                    source_uri text,
                    file_name text,
                    sha256 text,
                    parser_used text,
                    detail text not null,
                    metadata jsonb not null default '{}'::jsonb,
                    created_at timestamptz not null default now(),
                    updated_at timestamptz not null default now()
                );

                create table if not exists reindex_runs (
                    run_id uuid primary key default gen_random_uuid(),
                    tenant_id text not null,
                    source_id uuid references document_sources(source_id) on delete set null,
                    mode text not null,
                    status text not null,
                    detail text not null,
                    created_at timestamptz not null default now(),
                    updated_at timestamptz not null default now()
                );

                create table if not exists document_chunks (
                    chunk_id uuid primary key default gen_random_uuid(),
                    document_id uuid not null references documents(document_id) on delete cascade,
                    tenant_id text not null,
                    parent_chunk_id uuid references document_chunks(chunk_id) on delete cascade,
                    chunk_level text not null,
                    chunk_index integer not null,
                    chunk_text text not null,
                    start_char integer not null,
                    end_char integer not null,
                    strategy text not null,
                    embedding_version text,
                    source_uri text,
                    owner_dept text,
                    access_level integer not null,
                    tags jsonb not null default '[]'::jsonb,
                    metadata jsonb not null default '{}'::jsonb,
                    created_at timestamptz not null default now()
                );

                create index if not exists document_chunks_document_level_idx
                    on document_chunks (document_id, chunk_level, chunk_index);
                create index if not exists document_chunks_access_filter_idx
                    on document_chunks (tenant_id, access_level, owner_dept, chunk_level, chunk_index);
                create index if not exists document_chunks_source_idx
                    on document_chunks (tenant_id, source_uri);
                create index if not exists document_chunks_tsv_idx
                    on document_chunks using gin (to_tsvector('english', chunk_text));
                create index if not exists document_chunks_tags_gin_idx
                    on document_chunks using gin (tags jsonb_path_ops);
                create index if not exists document_chunks_metadata_gin_idx
                    on document_chunks using gin (metadata jsonb_path_ops);

                create table if not exists chunk_embeddings (
                    embedding_id uuid primary key default gen_random_uuid(),
                    chunk_id uuid not null references document_chunks(chunk_id) on delete cascade,
                    document_id uuid not null references documents(document_id) on delete cascade,
                    tenant_id text not null,
                    source_uri text,
                    owner_dept text,
                    access_level integer not null,
                    chunk_level text not null,
                    tags jsonb not null default '[]'::jsonb,
                    model_name text not null,
                    embedding_version text not null,
                    dimensions integer not null,
                    is_multilingual boolean not null default false,
                    embedding vector not null,
                    created_at timestamptz not null default now()
                );

                create unique index if not exists chunk_embeddings_chunk_version_idx
                    on chunk_embeddings (chunk_id, embedding_version);
                create index if not exists chunk_embeddings_filter_idx
                    on chunk_embeddings (tenant_id, access_level, owner_dept, chunk_level, embedding_version);
                create index if not exists chunk_embeddings_tags_gin_idx
                    on chunk_embeddings using gin (tags jsonb_path_ops);
                create index if not exists chunk_embeddings_source_idx
                    on chunk_embeddings (tenant_id, source_uri);
                create index if not exists chunk_embeddings_hnsw_cosine_idx
                    on chunk_embeddings using hnsw (embedding vector_cosine_ops);

                alter table documents enable row level security;
                alter table document_chunks enable row level security;
                alter table chunk_embeddings enable row level security;

                drop policy if exists documents_tenant_access_policy on documents;
                create policy documents_tenant_access_policy on documents
                    using (
                        tenant_id = current_setting('app.tenant_id', true)
                        and access_level <= coalesce(nullif(current_setting('app.user_clearance', true), ''), '0')::int
                        and (
                            owner_dept is null
                            or owner_dept = ''
                            or owner_dept = any(
                                coalesce(
                                    string_to_array(nullif(current_setting('app.user_departments', true), ''), ','),
                                    array[]::text[]
                                )
                            )
                        )
                    );

                drop policy if exists document_chunks_tenant_access_policy on document_chunks;
                create policy document_chunks_tenant_access_policy on document_chunks
                    using (
                        tenant_id = current_setting('app.tenant_id', true)
                        and access_level <= coalesce(nullif(current_setting('app.user_clearance', true), ''), '0')::int
                        and (
                            owner_dept is null
                            or owner_dept = ''
                            or owner_dept = any(
                                coalesce(
                                    string_to_array(nullif(current_setting('app.user_departments', true), ''), ','),
                                    array[]::text[]
                                )
                            )
                        )
                    );

                drop policy if exists chunk_embeddings_tenant_access_policy on chunk_embeddings;
                create policy chunk_embeddings_tenant_access_policy on chunk_embeddings
                    using (
                        tenant_id = current_setting('app.tenant_id', true)
                        and access_level <= coalesce(nullif(current_setting('app.user_clearance', true), ''), '0')::int
                        and (
                            owner_dept is null
                            or owner_dept = ''
                            or owner_dept = any(
                                coalesce(
                                    string_to_array(nullif(current_setting('app.user_departments', true), ''), ','),
                                    array[]::text[]
                                )
                            )
                        )
                    );

                insert into schema_migrations (version, description)
                values ('001_pgvector_storage', 'Initial pgvector schema with RLS and indexes')
                on conflict (version) do nothing;
                insert into schema_migrations (version, description)
                values ('002_department_rls', 'Department-aware RLS policies for retrieval tables')
                on conflict (version) do nothing;
                insert into schema_migrations (version, description)
                values ('003_freshness_reindexing', 'Source freshness, status, and reindex run tracking')
                on conflict (version) do nothing;
                """
            )

    async def ping(self) -> bool:
        if self._pool is None:
            return False
        async with self._pool.acquire() as connection:
            result = await connection.fetchval("select 1;")
        return result == 1

    async def get_source_by_uri(self, tenant_id: str, source_uri: str) -> dict | None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                select source_id, tenant_id, source_type, source_uri, display_name, mime_type,
                       owner_dept, access_level, tags, metadata, last_seen_sha256, status,
                       last_indexed_at, next_check_at, deleted_at,
                       created_at, updated_at
                from document_sources
                where tenant_id = $1 and source_uri = $2
                """,
                tenant_id,
                source_uri,
            )
        return dict(row) if row else None

    async def upsert_source(self, request: SourceRegistrationRequest) -> UUID:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            source_id = await connection.fetchval(
                """
                insert into document_sources (
                    tenant_id, source_type, source_uri, display_name, mime_type,
                    owner_dept, access_level, tags, metadata, status, next_check_at
                )
                values ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9::jsonb, 'pending', now())
                on conflict (tenant_id, source_uri) do update set
                    source_type = excluded.source_type,
                    display_name = excluded.display_name,
                    mime_type = excluded.mime_type,
                    owner_dept = excluded.owner_dept,
                    access_level = excluded.access_level,
                    tags = excluded.tags,
                    metadata = excluded.metadata,
                    status = 'pending',
                    next_check_at = now(),
                    deleted_at = null,
                    updated_at = now()
                returning source_id
                """,
                request.tenant_id,
                request.source_type,
                request.source_uri,
                request.display_name,
                request.mime_type,
                request.owner_dept,
                request.access_level,
                json.dumps(request.tags),
                json.dumps(request.metadata),
            )
        return source_id

    async def fetch_source(self, source_id: UUID, tenant_id: str) -> dict | None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                select source_id, tenant_id, source_type, source_uri, display_name, mime_type,
                       owner_dept, access_level, tags, metadata, last_seen_sha256, status,
                       last_indexed_at, next_check_at, deleted_at, created_at, updated_at
                from document_sources
                where source_id = $1 and tenant_id = $2
                """,
                source_id,
                tenant_id,
            )
        return dict(row) if row else None

    async def list_sources_due_for_reindex(self) -> list[dict]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                select source_id, tenant_id, source_type, source_uri, display_name, mime_type,
                       owner_dept, access_level, tags, metadata, last_seen_sha256, status,
                       last_indexed_at, next_check_at, deleted_at, created_at, updated_at
                from document_sources
                where status in ('pending', 'stale')
                   or (status = 'indexed' and next_check_at is not null and next_check_at <= now())
                order by next_check_at nulls first, updated_at asc
                """
            )
        return [dict(row) for row in rows]

    async def list_active_sources(self, tenant_id: str) -> list[dict]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                select source_id, tenant_id, source_type, source_uri, display_name, mime_type,
                       owner_dept, access_level, tags, metadata, last_seen_sha256, status,
                       last_indexed_at, next_check_at, deleted_at, created_at, updated_at
                from document_sources
                where tenant_id = $1 and deleted_at is null and status != 'deleted'
                order by updated_at desc
                """,
                tenant_id,
            )
        return [dict(row) for row in rows]

    async def list_sources_for_full_reindex(self, full_reindex_interval_hours: int) -> list[dict]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                select source_id, tenant_id, source_type, source_uri, display_name, mime_type,
                       owner_dept, access_level, tags, metadata, last_seen_sha256, status,
                       last_indexed_at, next_check_at, deleted_at, created_at, updated_at
                from document_sources
                where deleted_at is null
                  and status = 'indexed'
                  and (
                      last_indexed_at is null
                      or last_indexed_at <= now() - make_interval(hours => $1)
                  )
                order by last_indexed_at asc nulls first, updated_at asc
                """,
                full_reindex_interval_hours,
            )
        return [dict(row) for row in rows]

    async def mark_source_state(
        self,
        source_id: UUID,
        *,
        status: str,
        last_seen_sha256: str | None = None,
        next_check_at_minutes: int | None = None,
        deleted: bool = False,
    ) -> None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            await connection.execute(
                f"""
                update document_sources
                set status = $2,
                    last_seen_sha256 = coalesce($3, last_seen_sha256),
                    last_indexed_at = case when $2 = 'indexed' then now() else last_indexed_at end,
                    next_check_at = case
                        when $4 is null then next_check_at
                        else now() + make_interval(mins => $4)
                    end,
                    deleted_at = case when $5 then now() else deleted_at end,
                    updated_at = now()
                where source_id = $1
                """,
                source_id,
                status,
                last_seen_sha256,
                next_check_at_minutes,
                deleted,
            )

    async def create_reindex_run(
        self,
        *,
        tenant_id: str,
        mode: str,
        detail: str,
        source_id: UUID | None = None,
        status: str = "queued",
    ) -> UUID:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            return await connection.fetchval(
                """
                insert into reindex_runs (tenant_id, source_id, mode, status, detail)
                values ($1, $2, $3, $4, $5)
                returning run_id
                """,
                tenant_id,
                source_id,
                mode,
                status,
                detail,
            )

    async def update_reindex_run(self, run_id: UUID, *, status: str, detail: str) -> None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            await connection.execute(
                """
                update reindex_runs
                set status = $2, detail = $3, updated_at = now()
                where run_id = $1
                """,
                run_id,
                status,
                detail,
            )

    async def fetch_reindex_run(self, run_id: UUID) -> dict | None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                select run_id, tenant_id, source_id, mode, status, detail, created_at, updated_at
                from reindex_runs
                where run_id = $1
                """,
                run_id,
            )
        return dict(row) if row else None

    async def delete_documents_for_source(self, tenant_id: str, source_uri: str) -> int:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            result = await connection.execute(
                """
                delete from documents
                where tenant_id = $1 and source_uri = $2
                """,
                tenant_id,
                source_uri,
            )
        return int(result.split()[-1])

    async def create_job(
        self,
        *,
        tenant_id: str,
        status: str,
        detail: str,
        source_id: UUID | None = None,
        source_uri: str | None = None,
        file_name: str | None = None,
        sha256: str | None = None,
        parser_used: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> UUID:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            job_id = await connection.fetchval(
                """
                insert into ingestion_jobs (
                    tenant_id, status, source_id, source_uri, file_name,
                    sha256, parser_used, detail, metadata
                )
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb)
                returning job_id
                """,
                tenant_id,
                status,
                source_id,
                source_uri,
                file_name,
                sha256,
                parser_used,
                detail,
                json.dumps(metadata or {}),
            )
        return job_id

    async def update_job(
        self,
        job_id: UUID,
        *,
        status: str,
        detail: str,
        source_id: UUID | None = None,
        document_id: UUID | None = None,
        sha256: str | None = None,
        parser_used: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            await connection.execute(
                """
                update ingestion_jobs
                set status = $2,
                    detail = $3,
                    source_id = coalesce($4, source_id),
                    document_id = coalesce($5, document_id),
                    sha256 = coalesce($6, sha256),
                    parser_used = coalesce($7, parser_used),
                    metadata = coalesce($8::jsonb, metadata),
                    updated_at = now()
                where job_id = $1
                """,
                job_id,
                status,
                detail,
                source_id,
                document_id,
                sha256,
                parser_used,
                json.dumps(metadata) if metadata is not None else None,
            )

    async def fetch_job(self, job_id: UUID) -> IngestionJobResponse | None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                select job_id, tenant_id, status, source_id, document_id, source_uri, file_name,
                       sha256, parser_used, detail, metadata, created_at, updated_at
                from ingestion_jobs
                where job_id = $1
                """,
                job_id,
            )
        if row is None:
            return None
        return IngestionJobResponse(**dict(row))

    async def get_existing_document_by_hash(
        self, tenant_id: str, source_uri: str | None, sha256: str
    ) -> DocumentRecord | None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            if source_uri:
                row = await connection.fetchrow(
                    """
                    select document_id, source_id, tenant_id, source_type, source_uri, display_name,
                           mime_type, sha256, parse_provider, char_length(extracted_text) as text_length,
                           owner_dept, access_level, tags, extracted_metadata as metadata,
                           created_at, updated_at
                    from documents
                    where tenant_id = $1 and source_uri = $2 and sha256 = $3
                    order by updated_at desc
                    limit 1
                    """,
                    tenant_id,
                    source_uri,
                    sha256,
                )
            else:
                row = await connection.fetchrow(
                    """
                    select document_id, source_id, tenant_id, source_type, source_uri, display_name,
                           mime_type, sha256, parse_provider, char_length(extracted_text) as text_length,
                           owner_dept, access_level, tags, extracted_metadata as metadata,
                           created_at, updated_at
                    from documents
                    where tenant_id = $1 and sha256 = $2
                    order by updated_at desc
                    limit 1
                    """,
                    tenant_id,
                    sha256,
                )
        return DocumentRecord(**dict(row)) if row else None

    async def insert_document(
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
        embedding_version: str | None = None,
    ) -> DocumentRecord:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                insert into documents (
                    source_id, tenant_id, source_type, source_uri, display_name, mime_type,
                    sha256, parse_provider, embedding_version, extracted_text, extracted_metadata,
                    owner_dept, access_level, tags
                )
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, $12, $13, $14::jsonb)
                returning document_id, source_id, tenant_id, source_type, source_uri, display_name,
                          mime_type, sha256, parse_provider, char_length(extracted_text) as text_length,
                          owner_dept, access_level, tags, extracted_metadata as metadata,
                          created_at, updated_at
                """,
                source_id,
                tenant_id,
                source_type,
                source_uri,
                display_name,
                mime_type,
                sha256,
                parse_provider,
                embedding_version,
                extracted_text,
                json.dumps(extracted_metadata),
                owner_dept,
                access_level,
                json.dumps(tags),
            )
            if source_id is not None:
                await connection.execute(
                    """
                    update document_sources
                    set last_seen_sha256 = $2, updated_at = now()
                    where source_id = $1
                    """,
                    source_id,
                    sha256,
                )
        return DocumentRecord(**dict(row))

    async def insert_chunks(
        self,
        *,
        document_id: UUID,
        tenant_id: str,
        source_uri: str | None,
        owner_dept: str | None,
        access_level: int,
        tags: list[str],
        parents: list[dict],
        children: list[dict],
    ) -> tuple[list[ChunkRecord], list[ChunkRecord]]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        inserted_parents: list[ChunkRecord] = []
        inserted_children: list[ChunkRecord] = []
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                for parent in parents:
                    row = await connection.fetchrow(
                        """
                        insert into document_chunks (
                            document_id, tenant_id, parent_chunk_id, chunk_level, chunk_index,
                            chunk_text, start_char, end_char, strategy, embedding_version,
                            source_uri, owner_dept, access_level, tags, metadata
                        )
                        values ($1, $2, null, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13::jsonb, $14::jsonb)
                        returning chunk_id, document_id, tenant_id, parent_chunk_id, chunk_level,
                                  chunk_index, chunk_text as text, char_length(chunk_text) as text_length,
                                  start_char, end_char, strategy, metadata, created_at
                        """,
                        document_id,
                        tenant_id,
                        parent["chunk_level"],
                        parent["chunk_index"],
                        parent["text"],
                        parent["start_char"],
                        parent["end_char"],
                        parent["strategy"],
                        parent["embedding_version"],
                        source_uri,
                        owner_dept,
                        access_level,
                        json.dumps(tags),
                        json.dumps(parent["metadata"]),
                    )
                    inserted_parents.append(ChunkRecord(**dict(row)))

                for child in children:
                    parent_chunk_id = inserted_parents[child["parent_index"]].chunk_id
                    row = await connection.fetchrow(
                        """
                        insert into document_chunks (
                            document_id, tenant_id, parent_chunk_id, chunk_level, chunk_index,
                            chunk_text, start_char, end_char, strategy, embedding_version,
                            source_uri, owner_dept, access_level, tags, metadata
                        )
                        values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14::jsonb, $15::jsonb)
                        returning chunk_id, document_id, tenant_id, parent_chunk_id, chunk_level,
                                  chunk_index, chunk_text as text, char_length(chunk_text) as text_length,
                                  start_char, end_char, strategy, metadata, created_at
                        """,
                        document_id,
                        tenant_id,
                        parent_chunk_id,
                        child["chunk_level"],
                        child["chunk_index"],
                        child["text"],
                        child["start_char"],
                        child["end_char"],
                        child["strategy"],
                        child["embedding_version"],
                        source_uri,
                        owner_dept,
                        access_level,
                        json.dumps(tags),
                        json.dumps(child["metadata"]),
                    )
                    inserted_children.append(ChunkRecord(**dict(row)))
        return inserted_parents, inserted_children

    async def insert_chunk_embeddings(
        self,
        *,
        document_id: UUID,
        tenant_id: str,
        embeddings: list[dict],
    ) -> None:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        if not embeddings:
            return
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                for item in embeddings:
                    await connection.execute(
                        """
                        insert into chunk_embeddings (
                            chunk_id, document_id, tenant_id, source_uri, owner_dept, access_level,
                            chunk_level, tags, model_name, embedding_version, dimensions,
                            is_multilingual, embedding
                        )
                        values ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9, $10, $11, $12, $13::vector)
                        on conflict (chunk_id, embedding_version) do update set
                            source_uri = excluded.source_uri,
                            owner_dept = excluded.owner_dept,
                            access_level = excluded.access_level,
                            chunk_level = excluded.chunk_level,
                            tags = excluded.tags,
                            model_name = excluded.model_name,
                            dimensions = excluded.dimensions,
                            is_multilingual = excluded.is_multilingual,
                            embedding = excluded.embedding
                        """,
                        item["chunk_id"],
                        document_id,
                        tenant_id,
                        item["source_uri"],
                        item["owner_dept"],
                        item["access_level"],
                        item["chunk_level"],
                        json.dumps(item["tags"]),
                        item["model_name"],
                        item["embedding_version"],
                        item["dimensions"],
                        item["is_multilingual"],
                        self._vector_literal(item["vector"]),
                    )

    async def list_applied_migrations(self) -> list[dict]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        async with self._pool.acquire() as connection:
            rows = await connection.fetch(
                """
                select version, description, applied_at
                from schema_migrations
                order by applied_at asc
                """
            )
        return [dict(row) for row in rows]

    async def dense_retrieval(
        self,
        *,
        tenant_id: str,
        user_clearance: int,
        user_departments: list[str],
        query_vector: list[float],
        top_k: int,
        owner_dept: str | None = None,
        source_uri: str | None = None,
        tags: list[str] | None = None,
        chunk_level: str | None = None,
        embedding_version: str | None = None,
    ) -> list[dict]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        filters_sql, params = self._retrieval_filters(
            owner_dept=owner_dept,
            source_uri=source_uri,
            tags=tags,
            chunk_level=chunk_level,
            embedding_version=embedding_version,
            start_index=3,
        )
        query = f"""
            select
                c.chunk_id,
                c.document_id,
                c.tenant_id,
                c.chunk_level,
                c.chunk_index,
                c.chunk_text as text,
                c.source_uri,
                c.owner_dept,
                c.access_level,
                c.tags,
                c.strategy,
                c.embedding_version,
                c.metadata,
                1 - (e.embedding <=> $1::vector) as dense_score
            from chunk_embeddings e
            join document_chunks c on c.chunk_id = e.chunk_id
            where true
                {filters_sql}
            order by e.embedding <=> $1::vector asc
            limit $2
        """
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await self._set_access_context(
                    connection,
                    tenant_id=tenant_id,
                    user_clearance=user_clearance,
                    user_departments=user_departments,
                )
                rows = await connection.fetch(query, self._vector_literal(query_vector), top_k, *params)
        return [self._normalize_retrieval_row(dict(row), mode="dense") for row in rows]

    async def keyword_retrieval(
        self,
        *,
        tenant_id: str,
        user_clearance: int,
        user_departments: list[str],
        query_text: str,
        language: str,
        top_k: int,
        owner_dept: str | None = None,
        source_uri: str | None = None,
        tags: list[str] | None = None,
        chunk_level: str | None = None,
        embedding_version: str | None = None,
    ) -> list[dict]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        filters_sql, params = self._retrieval_filters(
            owner_dept=owner_dept,
            source_uri=source_uri,
            tags=tags,
            chunk_level=chunk_level,
            embedding_version=embedding_version,
            start_index=4,
        )
        query = f"""
            select
                c.chunk_id,
                c.document_id,
                c.tenant_id,
                c.chunk_level,
                c.chunk_index,
                c.chunk_text as text,
                c.source_uri,
                c.owner_dept,
                c.access_level,
                c.tags,
                c.strategy,
                c.embedding_version,
                c.metadata,
                ts_rank_cd(
                    to_tsvector($1, c.chunk_text),
                    websearch_to_tsquery($1, $2)
                ) as keyword_score
            from document_chunks c
            where
                to_tsvector($1, c.chunk_text) @@ websearch_to_tsquery($1, $2)
                {filters_sql}
            order by keyword_score desc
            limit $3
        """
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await self._set_access_context(
                    connection,
                    tenant_id=tenant_id,
                    user_clearance=user_clearance,
                    user_departments=user_departments,
                )
                rows = await connection.fetch(query, language, query_text, top_k, *params)
        return [self._normalize_retrieval_row(dict(row), mode="keyword") for row in rows]

    async def fetch_chunks_by_ids(
        self,
        *,
        tenant_id: str,
        user_clearance: int,
        user_departments: list[str],
        chunk_ids: list[str],
    ) -> list[dict]:
        if self._pool is None:
            raise RuntimeError("Postgres pool not initialized")
        if not chunk_ids:
            return []
        async with self._pool.acquire() as connection:
            async with connection.transaction():
                await self._set_access_context(
                    connection,
                    tenant_id=tenant_id,
                    user_clearance=user_clearance,
                    user_departments=user_departments,
                )
                rows = await connection.fetch(
                    """
                    select
                        c.chunk_id,
                        c.document_id,
                        c.tenant_id,
                        c.chunk_level,
                        c.chunk_index,
                        c.chunk_text as text,
                        c.source_uri,
                        c.owner_dept,
                        c.access_level,
                        c.tags,
                        c.strategy,
                        c.embedding_version,
                        c.metadata,
                        null::float as dense_score,
                        null::float as keyword_score,
                        null::float as fused_score
                    from document_chunks c
                    where c.chunk_id = any($1::uuid[])
                    """,
                    chunk_ids,
                )
        normalized = []
        for row in rows:
            item = dict(row)
            item["tags"] = item.get("tags") or []
            item["metadata"] = item.get("metadata") or {}
            normalized.append(item)
        return normalized

    async def _set_access_context(
        self,
        connection: asyncpg.Connection,
        *,
        tenant_id: str,
        user_clearance: int,
        user_departments: list[str],
    ) -> None:
        normalized_departments = ",".join(
            sorted({department.strip() for department in user_departments if department.strip()})
        )
        await connection.execute("set local app.tenant_id = $1", tenant_id)
        await connection.execute("set local app.user_clearance = $1", str(user_clearance))
        await connection.execute("set local app.user_departments = $1", normalized_departments)

    @staticmethod
    def _vector_literal(values: list[float]) -> str:
        return "[" + ",".join(f"{value:.6f}" for value in values) + "]"

    @staticmethod
    def _normalize_retrieval_row(row: dict, *, mode: str) -> dict:
        row["tags"] = row.get("tags") or []
        row["metadata"] = row.get("metadata") or {}
        if mode == "dense":
            row["keyword_score"] = None
            row["fused_score"] = None
        elif mode == "keyword":
            row["dense_score"] = None
            row["fused_score"] = None
        return row

    @staticmethod
    def _retrieval_filters(
        *,
        owner_dept: str | None,
        source_uri: str | None,
        tags: list[str] | None,
        chunk_level: str | None,
        embedding_version: str | None,
        start_index: int,
    ) -> tuple[str, list]:
        clauses: list[str] = []
        params: list = []
        next_index = start_index
        if owner_dept:
            clauses.append(f"and c.owner_dept = ${next_index}")
            params.append(owner_dept)
            next_index += 1
        if source_uri:
            clauses.append(f"and c.source_uri = ${next_index}")
            params.append(source_uri)
            next_index += 1
        if tags:
            clauses.append(f"and c.tags @> ${next_index}::jsonb")
            params.append(json.dumps(tags))
            next_index += 1
        if chunk_level:
            clauses.append(f"and c.chunk_level = ${next_index}")
            params.append(chunk_level)
            next_index += 1
        if embedding_version:
            clauses.append(f"and c.embedding_version = ${next_index}")
            params.append(embedding_version)
            next_index += 1
        return "\n                ".join(clauses), params
