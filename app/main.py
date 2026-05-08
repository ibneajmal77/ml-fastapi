import logging
import time
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from app.logging_config import REQUEST_ID_CTX
from app.metrics import metrics_response
from app.schemas import (
    CacheInvalidateRequest,
    ChatRequest,
    ChatResponse,
    DocumentIngestRequest,
    ExperimentOutcome,
    ExperimentUpdateRequest,
    WorkflowRequest,
)
from app.service import CopilotService, lifespan

app = FastAPI(title="Enterprise Copilot", lifespan=lifespan)
LOGGER = logging.getLogger(__name__)


def get_service(request: Request) -> CopilotService:
    return request.app.state.service


async def require_user(
    service: CopilotService = Depends(get_service),
    authorization: str | None = Header(default=None),
) -> dict:
    return await service.authenticator.require_user(authorization)


async def require_admin(
    service: CopilotService = Depends(get_service),
    authorization: str | None = Header(default=None),
) -> dict:
    claims = await service.authenticator.require_user(authorization)
    return service.authenticator.ensure_admin(claims)


def apply_claims_context(chat_request: ChatRequest, claims: dict, service: CopilotService) -> ChatRequest:
    principal_id = service.authenticator.principal_id(claims)
    # In local dev with auth disabled, tenant_id falls back to the request payload.
    # Production must enable auth so the tenant comes from verified token claims.
    return chat_request.model_copy(
        update={
            "user_id": principal_id,
            "tenant_id": service.authenticator.tenant_id(claims, chat_request.tenant_id),
            "allowed_connectors": service.authenticator.allowed_connectors(claims),
        }
    )


def apply_workflow_claims_context(
    workflow_request: WorkflowRequest,
    claims: dict,
    service: CopilotService,
) -> WorkflowRequest:
    principal_id = service.authenticator.principal_id(claims)
    # In local dev with auth disabled, tenant_id falls back to the request payload.
    # Production must enable auth so the tenant comes from verified token claims.
    return workflow_request.model_copy(
        update={
            "user_id": principal_id,
            "tenant_id": service.authenticator.tenant_id(claims, workflow_request.tenant_id),
            "allowed_connectors": service.authenticator.allowed_connectors(claims),
            "principal_id": principal_id,
        }
    )


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
    token = REQUEST_ID_CTX.set(request_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - start) * 1000.0
        LOGGER.exception(
            "request_failed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": duration_ms,
                }
            },
        )
        REQUEST_ID_CTX.reset(token)
        raise
    duration_ms = (time.perf_counter() - start) * 1000.0
    response.headers["x-request-id"] = request_id
    LOGGER.info(
        "request_completed",
        extra={
            "extra_fields": {
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            }
        },
    )
    REQUEST_ID_CTX.reset(token)
    return response


@app.get("/healthz")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
async def readiness(service: CopilotService = Depends(get_service)) -> dict[str, dict[str, str]]:
    checks = {
        "redis": "ok",
        "azure_openai_config": "ok",
    }
    try:
        await service.redis.ping()
    except Exception:
        checks["redis"] = "failed"
    if not service.settings.azure_openai_endpoint or not service.settings.azure_openai_api_key:
        checks["azure_openai_config"] = "missing"
    if any(value != "ok" for value in checks.values()):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "not_ready", "checks": checks},
        )
    return {"status": "ready", "checks": checks}


@app.get("/metrics")
async def metrics():
    return metrics_response()


@app.post("/v1/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    service: CopilotService = Depends(get_service),
    claims: dict = Depends(require_user),
):
    return await service.chat(apply_claims_context(request, claims, service))


@app.post("/v1/chat/stream")
async def chat_stream(
    request: ChatRequest,
    service: CopilotService = Depends(get_service),
    claims: dict = Depends(require_user),
):
    return StreamingResponse(
        service.stream_chat(apply_claims_context(request, claims, service)),
        media_type="text/event-stream",
    )


@app.get("/v1/admin/costs")
async def cost_snapshot(
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    return await service.costs.snapshot()


@app.get("/v1/admin/experiments")
async def experiments_snapshot(
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    return {
        "registry": service.experiments.list_experiments(),
        "recent_assignments": await service.experiments.recent_assignments(),
        "recent_outcomes": await service.experiments.recent_outcomes(),
    }


@app.post("/v1/admin/experiments/outcomes")
async def record_experiment_outcome(
    outcome: ExperimentOutcome,
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    await service.experiments.log_outcome(outcome)
    return {"status": "recorded"}


@app.get("/v1/admin/experiments/{route}/evaluation")
async def evaluate_experiment(
    route: str,
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    return await service.experiments.evaluate_experiment(route)


@app.get("/v1/admin/quality-report")
async def quality_report(
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    return await service.analytics.build_quality_report()


@app.post("/v1/admin/documents/ingest")
async def ingest_document(
    request: DocumentIngestRequest,
    service: CopilotService = Depends(get_service),
    claims: dict = Depends(require_admin),
):
    tenant_id = service.authenticator.tenant_id(claims)
    chunks = await service.ingestion.ingest(tenant_id, request)
    return {"status": "ingested", "chunks": chunks}


@app.post("/v1/workflows/run")
async def run_workflow(
    request: WorkflowRequest,
    service: CopilotService = Depends(get_service),
    claims: dict = Depends(require_user),
):
    return await service.workflows.run(apply_workflow_claims_context(request, claims, service))


@app.post("/v1/admin/router/retrain")
async def retrain_router(
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    return await service.admin.retrain_router()


@app.post("/v1/admin/router/rollback")
async def rollback_router(
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    return await service.admin.rollback_router()


@app.post("/v1/admin/experiments/update")
async def update_experiment(
    request: ExperimentUpdateRequest,
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    return await service.admin.update_experiment(request)


@app.post("/v1/admin/cache/invalidate")
async def invalidate_cache(
    request: CacheInvalidateRequest,
    service: CopilotService = Depends(get_service),
    _: dict = Depends(require_admin),
):
    await service.admin.invalidate_cache(request)
    return {"status": "invalidated"}
