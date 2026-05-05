# Enterprise RAG Knowledge Assistant

This is the foundation scaffold for Project 2.

It currently includes:

- FastAPI app skeleton
- config and environment management
- request/response schemas
- health and metrics endpoints
- Redis wiring
- Postgres wiring
- source registration API
- file upload ingestion API
- parser abstraction with unstructured and Azure Document Intelligence hooks
- file hash change detection
- ingestion job tracking
- incremental source sync and reindex job tracking
- delete cleanup and background freshness polling
- golden dataset and offline RAG evaluation gate
- Langfuse-compatible tracing
- Prometheus metrics and Grafana dashboard artifacts
- retrieval and rerank caching
- auth, rate limiting, and circuit-breaker hardening
- recursive and semantic chunking
- parent-child chunk storage design
- Azure OpenAI embeddings wrapper
- embedding batching, retries, timeout controls, and version metadata
- pgvector storage schema with vector indexes
- row-level security oriented access design
- migration artifacts for schema review
- dense, keyword, and hybrid retrieval scaffolding
- RRF fusion with filter-aware query path
- query-time tenant, clearance, and department access controls
- Cohere reranking with fallback and instrumentation
- advanced retrieval with multi-query and HyDE scaffolding
- context assembly with budgets, compression, and citation mapping
- grounded answer generation from assembled context
- Docker and docker-compose
- basic CI

## Run locally

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
```

## Run with containers

```bash
docker compose up --build
```

This starts:

- `rag-api` on `:8080`
- `postgres` on `:5432`
- `redis` on `:6379`
- `prometheus` on `:9090`
- `grafana` on `:3000`

## Current endpoints

- `GET /healthz`
- `GET /readyz`
- `GET /metrics`
- `GET /v1/foundation/info`
- `POST /v1/ingestion/sources`
- `POST /v1/ingestion/files`
- `GET /v1/ingestion/jobs/{job_id}`
- `POST /v1/index/sources/sync`
- `POST /v1/index/reindex`
- `POST /v1/retrieval/search`
- `GET /v1/retrieval/evaluate`
- `GET /v1/evals/rag`
- `POST /v1/context/assemble`
- `POST /v1/answer/generate`

## Notes

This project now includes ingestion, incremental freshness/reindexing, chunking, embeddings,
storage, retrieval, access control, reranking, advanced retrieval, grounded answer generation,
RAG evaluation scaffolding, runtime observability, performance caching, and production hardening.

## Evaluation

Golden datasets live under `evals/`.

- `evals/retrieval_eval.json` supports baseline vs advanced retrieval comparison
- `evals/rag_golden_dataset.json` supports full RAG scoring with:
  - faithfulness
  - answer relevance
  - context precision@k
  - pass/fail thresholds

Run the offline gate with:

```bash
python scripts/run_evals.py
```

## Observability

The service now exposes observability in three layers:

- Prometheus metrics at `GET /metrics`
- Langfuse-compatible trace hooks around retrieval, rerank, context assembly, and generation
- Grafana dashboard JSON under `ops/grafana/dashboards/rag-observability.json`

Key metrics now cover:

- HTTP latency
- retrieval latency by stage
- rerank latency
- generation latency
- cache hit, miss, write, and invalidate counts
- embedding, rerank, and generation estimated cost
- offline faithfulness, answer relevance, context precision@k, and pass rate

Ops notes live in:

- [ops/README.md](D:/Projects/AI/Project1/project2-rag/ops/README.md:1)

## Caching

The service now supports:

- retrieval response caching in Redis
- rerank result caching in Redis
- cache invalidation on source refresh and delete cleanup
- concurrent dense + keyword retrieval for hybrid queries

Relevant settings:

- `ENABLE_RETRIEVAL_CACHE`
- `RETRIEVAL_CACHE_TTL_SECONDS`
- `ENABLE_RERANK_CACHE`
- `RERANK_CACHE_TTL_SECONDS`
- `CACHE_NAMESPACE`

## Production Hardening

The service now includes structural production controls for:

- bearer-auth integration with tenant and role extraction
- admin-only protection for control-plane endpoints
- distributed rate limiting with Redis
- circuit breakers around outbound parser/model dependencies
- environment and secret resolution scaffolding
- non-root container runtime and container health checks
- Azure Container Apps deployment manifest

Storage schema notes live in:

- [migrations/README.md](D:/Projects/AI/Project1/project2-rag/migrations/README.md:1)
