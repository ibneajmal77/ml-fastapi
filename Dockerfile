FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY requirements.lock.txt /app/
RUN python -m pip install --upgrade pip && pip install --no-cache-dir -r requirements.lock.txt

COPY pyproject.toml README.md /app/
COPY app /app/app
COPY prompts /app/prompts
COPY experiments /app/experiments
COPY evals /app/evals
COPY data /app/data
COPY dashboards /app/dashboards
COPY scripts /app/scripts
COPY tests /app/tests

RUN pip install --no-cache-dir --no-deps . \
    && rm -rf build *.egg-info \
    && mkdir -p /app/models \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app app \
    && chown -R app:app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/healthz" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${UVICORN_WORKERS:-2}"]
