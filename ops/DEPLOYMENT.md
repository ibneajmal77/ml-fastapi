# Deployment Notes

## Runtime

- Build with the root `Dockerfile`.
- Start locally with `docker compose up --build`.
- Set `UVICORN_WORKERS` / `WEB_CONCURRENCY` based on CPU allocation.

## Latency Controls

- `ENABLE_WARMUP=true` warms the embedding path at startup.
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
