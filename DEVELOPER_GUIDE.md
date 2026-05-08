# Developer Guide: Enterprise AI Copilot

This guide covers the active Project1 application only: the Enterprise Copilot FastAPI service in `app/`.

## Project Layout

```text
Project1/
|-- app/                         FastAPI service code
|-- tests/                       Pytest test suite
|-- prompts/registry.yaml        Prompt versions and variants
|-- experiments/registry.yaml    Experiment weights
|-- data/                        Router training/eval data
|-- evals/golden_dataset.yaml    Offline eval cases
|-- scripts/                     Eval, router training, promotion, rollback helpers
|-- ops/                         Prometheus and Grafana config
|-- migrations/                  Redis/config migration notes
|-- Dockerfile                   Application container
|-- docker-compose.yml           Local app, Redis, Prometheus, Grafana stack
|-- pyproject.toml               Package/tool config
`-- requirements.lock.txt        Pinned Python dependencies
```

## Main Runtime Components

- `app/main.py`: FastAPI routes and request middleware.
- `app/service.py`: composition root and chat orchestration.
- `app/config.py`: typed environment settings.
- `app/llm.py`: Azure OpenAI client wrapper.
- `app/auth.py`: Azure AD bearer-token validation.
- `app/memory.py`: Redis-backed conversation memory.
- `app/cache.py`: Redis-backed semantic cache.
- `app/retrieval.py`: Redis-backed retrieval index.
- `app/tools.py` and `app/connectors.py`: enterprise tool gateway.
- `app/safety.py` and `app/redaction.py`: safety checks and PII redaction.
- `app/metrics.py`: Prometheus metrics.
- `app/tracing.py`: optional Langfuse tracing.

## External Dependencies

Python packages are pinned in `requirements.lock.txt`. The active external services are:

- Azure OpenAI
- Azure AD / Microsoft Entra ID
- Optional Azure Key Vault
- Redis
- Optional Langfuse
- Prometheus
- Grafana
- Optional enterprise API connector configured by `ENTERPRISE_API_BASE_URL`

## Local Commands

Install with pinned dependencies:

```bash
pip install -r requirements.lock.txt
```

Run locally:

```bash
uvicorn app.main:app --reload
```

Run tests and lint:

```bash
pytest
ruff check .
```

Run with Docker:

```bash
docker compose up --build
```

Validate the Docker image:

```bash
docker build -t enterprise-copilot .
docker run --rm enterprise-copilot python -m pytest
docker run --rm enterprise-copilot python -m ruff check .
```
