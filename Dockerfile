FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md /app/
COPY app /app/app
COPY prompts /app/prompts
COPY experiments /app/experiments
COPY evals /app/evals
COPY data /app/data
COPY dashboards /app/dashboards
COPY scripts /app/scripts
COPY tests /app/tests

RUN python -m pip install --upgrade pip && pip install .

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-2}"]
