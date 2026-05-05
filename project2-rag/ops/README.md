# Observability Stack

Local observability assets for Project 2 live here.

Included:

- `prometheus/prometheus.yml` for scraping `rag-api`
- `grafana/provisioning/` for auto-loading the datasource and dashboards
- `grafana/dashboards/rag-observability.json` for latency, quality, and cost
- `azure-container-app.yaml` as a starter Azure Container Apps deployment manifest

With `docker compose up --build`, the local endpoints are:

- RAG API: `http://localhost:8080`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000`

Grafana default credentials in `docker-compose.yml`:

- username: `admin`
- password: `admin`
