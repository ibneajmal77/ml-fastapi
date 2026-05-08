# Deployment Notes

## Runtime

- Build with the root `Dockerfile`.
- Start locally with `docker compose up --build`.
- The image installs pinned external dependencies from `requirements.lock.txt`.
- Run validation inside Docker with:
  - `docker run --rm enterprise-copilot python -m pytest`
  - `docker run --rm enterprise-copilot python -m ruff check .`
- Set `UVICORN_WORKERS` / `WEB_CONCURRENCY` based on CPU allocation.
- Use `GET /healthz` for liveness and `GET /readyz` for dependency/config readiness.

## Required Runtime Variables

Set these in `.env`, CI/CD secrets, Kubernetes secrets, or the platform secret store:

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
- one or more of `ADMIN_USER_IDS`, `ADMIN_ROLES`, or `ADMIN_GROUPS`

## Latency Controls

- `ENABLE_WARMUP=true` warms the embedding path at startup after real Azure OpenAI credentials are configured.
- Keep at least one warm instance in production to avoid cold-start SLA breaches.
- Use multiple workers only after validating memory footprint and connection pool sizing.

## Monitoring

- Prometheus scrape config: [ops/prometheus/prometheus.yml](/D:/Projects/AI/Project1/ops/prometheus/prometheus.yml:1)
- Grafana provisioning:
  [ops/grafana/provisioning/datasources/prometheus.yml](/D:/Projects/AI/Project1/ops/grafana/provisioning/datasources/prometheus.yml:1)
  [ops/grafana/provisioning/dashboards/dashboards.yml](/D:/Projects/AI/Project1/ops/grafana/provisioning/dashboards/dashboards.yml:1)

## Abuse Controls

- `REQUESTS_PER_MINUTE`
- `REQUESTS_PER_10_SECONDS`
- `ABUSE_BURST_THRESHOLD`
- `ABUSE_BLOCK_SECONDS`
