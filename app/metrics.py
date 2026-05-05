from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.responses import Response

REQUEST_COUNTER = Counter(
    "copilot_requests_total",
    "Total number of chat requests",
    ["route", "stream"],
)
REQUEST_LATENCY = Histogram(
    "copilot_request_latency_seconds",
    "Chat request latency in seconds",
    ["route", "stream"],
)
CACHE_POLICY_DECISIONS = Counter(
    "copilot_cache_policy_decisions_total",
    "Cache policy decisions",
    ["route", "decision"],
)
CACHE_LOOKUPS = Counter("copilot_cache_lookups_total", "Semantic cache lookups", ["route"])
CACHE_HITS = Counter("copilot_cache_hits_total", "Semantic cache hits", ["route"])
ESTIMATED_COST = Counter(
    "copilot_estimated_cost_usd_total",
    "Estimated model cost in USD",
    ["route", "model"],
)
ROUTER_DECISIONS = Counter(
    "copilot_router_decisions_total",
    "Router decisions by source",
    ["route", "source"],
)
PROMPT_VARIANT_ASSIGNMENT = Counter(
    "copilot_prompt_variant_assignments_total",
    "Prompt variant assignment count",
    ["route", "version", "variant", "experiment"],
)
ACTIVE_PROMPT_VERSION = Gauge(
    "copilot_prompt_version_info",
    "Prompt version marker",
    ["route", "version", "variant", "experiment"],
)


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
