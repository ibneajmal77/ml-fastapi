# Endpoint Request -> Response Cycle

This file explains how the active Enterprise Copilot API handles requests.

There is one FastAPI app in this project:

1. `app/main.py` -> **Enterprise Copilot**

## Common Request Flow

For most endpoints, the request goes through these steps:

1. The HTTP request reaches FastAPI in `app/main.py`.
2. The `log_requests` middleware creates or reuses `x-request-id`.
3. The middleware measures latency and logs method, path, status code, and duration.
4. If the endpoint uses `Depends(require_user)`, the app checks the `Authorization` header.
5. If auth is disabled, the app uses a local dev user.
6. If auth is enabled, the JWT bearer token is decoded and validated against Azure AD settings.
7. FastAPI validates request body/query/path data using Pydantic schemas.
8. The endpoint gets the shared `CopilotService` from app state.
9. The service may use Redis, Azure OpenAI, prompt registries, retrieval storage, workflow tools, or metrics.
10. The endpoint returns JSON or an SSE stream.
11. The middleware adds `x-request-id` and logs completion.

FastAPI also exposes framework-generated docs endpoints unless disabled:

- `GET /openapi.json`
- `GET /docs`
- `GET /redoc`

## Endpoints

### `GET /healthz`

Returns basic process liveness:

```json
{"status": "ok"}
```

### `GET /readyz`

Checks dependency/config readiness:

- Redis ping
- Azure OpenAI endpoint/API key presence

Returns `200` when ready and `503` when required runtime dependencies are missing.

### `GET /metrics`

Returns Prometheus metrics from `app.metrics.metrics_response()`.

### `POST /v1/chat`

Main non-streaming chat endpoint.

High-level flow:

1. Auth claims are applied to user/tenant context.
2. Input budget and safety checks run.
3. PII is redacted and input may be truncated.
4. Rate limiting is checked in Redis.
5. The router chooses the route/model.
6. Prompt version/variant is selected.
7. Conversation history and retrieval context are loaded.
8. Semantic cache is checked if enabled.
9. Azure OpenAI is called for text, structured output, or tool use.
10. Memory, costs, metrics, tracing, cache, and experiment outcomes are updated.
11. A `ChatResponse` is returned.

### `POST /v1/chat/stream`

Streaming chat endpoint.

It shares the same preparation path as `/v1/chat`, then returns Server-Sent Events:

- `token`
- `tool_result`
- `done`
- `error`

### `GET /v1/admin/costs`

Admin-only cost snapshot from Redis-backed cost tracking.

### `GET /v1/admin/experiments`

Admin-only prompt experiment registry, recent assignments, and outcomes.

### `POST /v1/admin/experiments/outcomes`

Admin-only endpoint for recording experiment outcomes.

### `GET /v1/admin/experiments/{route}/evaluation`

Admin-only endpoint for evaluating experiment performance for a route.

### `GET /v1/admin/quality-report`

Admin-only quality report from offline analytics.

### `POST /v1/admin/documents/ingest`

Admin-only manual document ingestion endpoint.

Flow:

1. Request validates as `DocumentIngestRequest`.
2. Tenant comes from verified claims when auth is enabled.
3. Content is chunked.
4. Chunk embeddings are created with Azure OpenAI.
5. Chunks are stored in the Redis-backed retrieval index.

### `POST /v1/workflows/run`

Runs a multi-step tool workflow for an authenticated user.

### `POST /v1/admin/router/retrain`

Admin-only learned-router retraining endpoint.

### `POST /v1/admin/router/rollback`

Admin-only learned-router rollback endpoint.

### `POST /v1/admin/experiments/update`

Admin-only endpoint for changing experiment variant weights.

### `POST /v1/admin/cache/invalidate`

Admin-only semantic cache invalidation endpoint.

## Startup

When the app starts:

1. `lifespan()` in `app/service.py` runs.
2. Settings are loaded.
3. Logging is configured.
4. Runtime secrets are resolved from Azure Key Vault when enabled.
5. Redis client is created.
6. `CopilotService` is created and stored on `app.state.service`.
7. Warmup may call embeddings if `ENABLE_WARMUP=true`.

## Summary

The active app is responsible for:

- chat
- streaming chat
- prompt routing
- tool workflows
- semantic cache
- Redis-backed memory/retrieval/events
- cost tracking
- experiments
- admin operations
- Prometheus metrics
