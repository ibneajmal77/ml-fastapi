from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.responses import Response

REQUESTS_TOTAL = Counter(
    "rag_requests_total",
    "Total number of HTTP requests handled by the RAG service",
    ["path", "method"],
)
REQUEST_LATENCY_SECONDS = Histogram(
    "rag_request_latency_seconds",
    "HTTP request latency in seconds",
    ["path", "method"],
)
CACHE_OPERATIONS_TOTAL = Counter(
    "rag_cache_operations_total",
    "Total cache operations by cache name and outcome",
    ["cache_name", "outcome"],
)
POSTGRES_HEALTH = Gauge(
    "rag_postgres_health",
    "Postgres connectivity health, 1 for healthy and 0 for unhealthy",
)
REDIS_HEALTH = Gauge(
    "rag_redis_health",
    "Redis connectivity health, 1 for healthy and 0 for unhealthy",
)
INGESTION_JOBS_TOTAL = Counter(
    "rag_ingestion_jobs_total",
    "Total ingestion jobs processed by status",
    ["status", "parser"],
)
CHUNKS_CREATED_TOTAL = Counter(
    "rag_chunks_created_total",
    "Total chunks created by level and strategy",
    ["level", "strategy"],
)
EMBEDDING_BATCHES_TOTAL = Counter(
    "rag_embedding_batches_total",
    "Total embedding batches processed",
    ["provider", "mode"],
)
EMBEDDING_VECTORS_TOTAL = Counter(
    "rag_embedding_vectors_total",
    "Total embedding vectors generated",
    ["provider", "mode"],
)
EMBEDDING_ESTIMATED_COST_USD_TOTAL = Counter(
    "rag_embedding_estimated_cost_usd_total",
    "Estimated embedding cost in USD",
    ["provider", "model", "mode"],
)
EMBEDDING_TOKEN_ESTIMATE_TOTAL = Counter(
    "rag_embedding_token_estimate_total",
    "Estimated embedding input tokens processed",
    ["provider", "mode"],
)
RETRIEVAL_REQUESTS_TOTAL = Counter(
    "rag_retrieval_requests_total",
    "Total retrieval requests by mode",
    ["mode"],
)
RETRIEVAL_HITS_TOTAL = Counter(
    "rag_retrieval_hits_total",
    "Total retrieval hits returned by mode",
    ["mode"],
)
RETRIEVAL_LATENCY_SECONDS = Histogram(
    "rag_retrieval_latency_seconds",
    "Retrieval pipeline latency in seconds",
    ["mode", "stage"],
)
ADVANCED_RETRIEVAL_REQUESTS_TOTAL = Counter(
    "rag_advanced_retrieval_requests_total",
    "Total advanced retrieval feature usage",
    ["feature"],
)
RERANK_REQUESTS_TOTAL = Counter(
    "rag_rerank_requests_total",
    "Total reranker requests by provider and outcome",
    ["provider", "outcome"],
)
RERANK_LATENCY_SECONDS = Histogram(
    "rag_rerank_latency_seconds",
    "Reranker latency in seconds",
    ["provider"],
)
RERANK_ESTIMATED_COST_USD_TOTAL = Counter(
    "rag_rerank_estimated_cost_usd_total",
    "Estimated reranker cost in USD",
    ["provider", "model"],
)
CONTEXT_ASSEMBLY_LATENCY_SECONDS = Histogram(
    "rag_context_assembly_latency_seconds",
    "Context assembly latency in seconds",
)
GENERATION_REQUESTS_TOTAL = Counter(
    "rag_generation_requests_total",
    "Total grounded answer generation attempts",
    ["provider", "outcome"],
)
GENERATION_LATENCY_SECONDS = Histogram(
    "rag_generation_latency_seconds",
    "Answer generation latency in seconds",
    ["provider", "model"],
)
GENERATION_ESTIMATED_COST_USD_TOTAL = Counter(
    "rag_generation_estimated_cost_usd_total",
    "Estimated answer generation cost in USD",
    ["provider", "model"],
)
REINDEX_RUNS_TOTAL = Counter(
    "rag_reindex_runs_total",
    "Total reindex runs by mode and status",
    ["mode", "status"],
)
RAG_EVAL_FAITHFULNESS = Gauge(
    "rag_eval_faithfulness_score",
    "Latest offline RAG faithfulness score",
)
RAG_EVAL_ANSWER_RELEVANCE = Gauge(
    "rag_eval_answer_relevance_score",
    "Latest offline RAG answer relevance score",
)
RAG_EVAL_CONTEXT_PRECISION = Gauge(
    "rag_eval_context_precision_score",
    "Latest offline RAG context precision at k",
)
RAG_EVAL_PASS_RATE = Gauge(
    "rag_eval_pass_rate",
    "Latest offline RAG evaluation pass rate",
)


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
