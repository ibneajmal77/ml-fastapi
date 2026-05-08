# Understanding This Project

This repository contains one active application: an Enterprise AI Copilot backend.

## What It Does

The service provides a private company assistant that can:

- answer chat requests,
- stream responses with Server-Sent Events,
- route requests to different Azure OpenAI deployments,
- use approved enterprise tools,
- remember conversation context in Redis,
- retrieve manually ingested document chunks,
- enforce safety and rate limits,
- track cost and quality metrics,
- expose Prometheus metrics and Grafana dashboards.

## Main Technologies

| Technology | Purpose |
| --- | --- |
| Python 3.11 | Application runtime |
| FastAPI | HTTP API framework |
| Uvicorn | ASGI web server |
| Pydantic | Request/response validation and settings |
| Azure OpenAI | Chat, structured output, embeddings, summaries |
| Redis | Memory, rate limits, cache, events, retrieval index |
| Prometheus | Metrics collection |
| Grafana | Metrics dashboards |
| Langfuse | Optional AI tracing |
| Azure AD / Microsoft Entra ID | Authentication |
| Azure Key Vault | Optional secret resolution |
| Docker | Repeatable runtime packaging |
| GitHub Actions | CI checks |
| pytest | Tests |
| Ruff | Linting |

## Runtime Services

The local Docker stack starts:

- `copilot` on port `8000`,
- `redis` on port `6379`,
- `prometheus` on port `9090`,
- `grafana` on port `3000`.

## Required Production Configuration

Set these for real chat traffic:

- `AZURE_OPENAI_ENDPOINT`
- `AZURE_OPENAI_API_KEY`
- `AZURE_OPENAI_CHAT_DEPLOYMENT`
- `AZURE_OPENAI_SMALL_CHAT_DEPLOYMENT`
- `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`
- `REDIS_URL`

For staging and production, also set:

- `ENABLE_AUTH=true`
- `AZURE_AD_TENANT_ID`
- `AZURE_AD_AUDIENCE`
- `AZURE_AD_ISSUER`
- at least one admin control: `ADMIN_USER_IDS`, `ADMIN_ROLES`, or `ADMIN_GROUPS`

## Deployment

The root `Dockerfile` installs pinned dependencies from `requirements.lock.txt`, installs the app package, switches to a non-root user, and exposes `/healthz` for container liveness.

Use `/readyz` for readiness because it checks Redis and required Azure OpenAI configuration.
