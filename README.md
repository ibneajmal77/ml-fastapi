# Enterprise Copilot

FastAPI scaffold for an internal enterprise copilot with:

- Azure OpenAI model routing
- SSE streaming
- Redis conversation memory
- Structured outputs
- Tool calling gateway
- Optional Langfuse tracing
- Prometheus metrics
- Prompt versioning and A/B variants
- Semantic cache and cost instrumentation
- Offline eval runner and dashboard artifacts
- Learned router training and quality analytics
- Experiment registry and broader enterprise tool stubs
- Pinned dependency lockfile and request-level structured logging

## Documentation

Full beginner-friendly documentation lives in:

- [docs/README.md](D:/Projects/AI/Project1/docs/README.md:1)

Recommended reading order:

1. [Project Overview](D:/Projects/AI/Project1/docs/01-overview.md:1)
2. [How A Request Flows](D:/Projects/AI/Project1/docs/02-request-flow.md:1)
3. [Architecture By Module](D:/Projects/AI/Project1/docs/03-architecture.md:1)
4. [Core Concepts Explained Simply](D:/Projects/AI/Project1/docs/04-concepts.md:1)
5. [Security, Safety, And Guardrails](D:/Projects/AI/Project1/docs/05-security-and-safety.md:1)
6. [Retrieval, Ingestion, Memory, And Workflows](D:/Projects/AI/Project1/docs/06-product-systems.md:1)
7. [API Guide](D:/Projects/AI/Project1/docs/07-api-guide.md:1)
8. [Operations, Deployment, And Monitoring](D:/Projects/AI/Project1/docs/08-operations.md:1)
9. [Testing, Evaluation, And Quality](D:/Projects/AI/Project1/docs/09-quality-and-testing.md:1)
10. [Current Limitations And Improvement Areas](D:/Projects/AI/Project1/docs/10-limitations.md:1)
11. [Glossary](D:/Projects/AI/Project1/docs/11-glossary.md:1)

## Run

```bash
uvicorn app.main:app --reload
```

Pinned dependencies are in `requirements.lock.txt`.

## Containers

```bash
docker compose up --build
```

This starts:

- `copilot` on `:8000`
- `redis` on `:6379`
- `prometheus` on `:9090`
- `grafana` on `:3000`

Docker installs the pinned external dependencies from `requirements.lock.txt`, including the
test tools, so validation does not depend on host Python:

```bash
docker build -t enterprise-copilot .
docker run --rm enterprise-copilot python -m pytest
docker run --rm enterprise-copilot python -m ruff check .
```

For real chat traffic, create `.env` from `.env.example` and set at least:

- `AZURE_OPENAI_ENDPOINT`
- `AZURE_OPENAI_API_KEY`
- `AZURE_OPENAI_CHAT_DEPLOYMENT`
- `AZURE_OPENAI_SMALL_CHAT_DEPLOYMENT`
- `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`

Compose overrides `REDIS_URL` to `redis://redis:6379/0` so the app container talks to the
Redis service instead of its own localhost. Warmup is controlled by `ENABLE_WARMUP`; it is
disabled by default for local containers until real Azure OpenAI credentials are configured.

## Endpoints

- `GET /healthz`
- `GET /readyz`
- `GET /metrics`
- `POST /v1/chat`
- `POST /v1/chat/stream`
- `GET /v1/admin/costs`
- `GET /v1/admin/experiments`
- `GET /v1/admin/quality-report`
- `POST /v1/admin/documents/ingest`
- `POST /v1/workflows/run`
- `POST /v1/admin/router/retrain`
- `POST /v1/admin/router/rollback`
- `POST /v1/admin/experiments/update`
- `POST /v1/admin/cache/invalidate`
