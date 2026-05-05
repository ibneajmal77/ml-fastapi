# Storage And Migrations

This project currently applies schema setup at startup from the application code in [app/db.py](D:/Projects/AI/Project1/project2-rag/app/db.py:1).

The SQL in this folder exists for two reasons:

1. to make the schema explicit and reviewable
2. to provide a path toward a real migration runner later

## Current migration set

- [001_pgvector_storage.sql](D:/Projects/AI/Project1/project2-rag/migrations/001_pgvector_storage.sql:1)

## What this migration adds

- PostgreSQL `vector` extension via `pgvector`
- `documents` table
- `document_chunks` table
- `chunk_embeddings` table
- metadata filter indexes
- HNSW vector index for cosine search
- row-level security policies using query-time tenant and clearance settings
- department-aware query-time access enforcement
- `schema_migrations` tracking table

## Query-time access model

The storage layer is designed so access control is enforced in SQL, not after retrieval.

The intended pattern is:

- `SET LOCAL app.tenant_id = 'tenant-a'`
- `SET LOCAL app.user_clearance = '2'`
- `SET LOCAL app.user_departments = 'legal,compliance'`

Then all vector and chunk queries automatically respect the row-level security policies.
