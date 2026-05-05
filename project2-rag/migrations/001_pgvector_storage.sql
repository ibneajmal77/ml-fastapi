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
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create unique index if not exists document_sources_tenant_uri_idx
    on document_sources (tenant_id, source_uri);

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
