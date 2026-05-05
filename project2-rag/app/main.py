import logging
import time
import uuid
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile

from app.logging_config import REQUEST_ID_CTX
from app.metrics import REQUEST_LATENCY_SECONDS, REQUESTS_TOTAL, metrics_response
from app.schemas import (
    AnswerGenerationRequest,
    AnswerGenerationResponse,
    ContextAssemblyRequest,
    ContextAssemblyResponse,
    FileIngestMetadata,
    FileIngestResponse,
    FoundationInfoResponse,
    HealthResponse,
    IngestionJobResponse,
    RagEvalSummary,
    ReindexRequest,
    ReindexRunResponse,
    RetrievalEvalSummary,
    RetrievalRequest,
    RetrievalResponse,
    SourceSyncRequest,
    SourceRegistrationRequest,
    SourceRegistrationResponse,
)
from app.service import RagFoundationService, lifespan

LOGGER = logging.getLogger(__name__)


def get_service(request: Request) -> RagFoundationService:
    return request.app.state.service


async def get_auth_context(request: Request) -> object:
    if hasattr(request.app.state, "service"):
        service = get_service(request)
        return await service.auth.authenticate(request)
    return None


async def resolve_auth_context(
    request: Request,
    service: RagFoundationService = Depends(get_service),
) -> object:
    if not hasattr(service, "auth"):
        return None
    return await service.auth.authenticate(request)


async def require_admin(
    service: RagFoundationService = Depends(get_service),
    auth_context=Depends(resolve_auth_context),
):
    if auth_context is None or not hasattr(service, "auth"):
        return auth_context
    service.auth.require_admin(auth_context)
    return auth_context


def create_app(lifespan_handler=lifespan) -> FastAPI:
    app = FastAPI(title="Enterprise RAG Assistant", lifespan=lifespan_handler)
    unauthenticated_paths = {"/healthz", "/readyz", "/metrics"}

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
        token = REQUEST_ID_CTX.set(request_id)
        start = time.perf_counter()
        path = request.url.path
        method = request.method
        auth_context = None
        if hasattr(request.app.state, "service") and path not in unauthenticated_paths:
            service = get_service(request)
            auth_context = await service.auth.authenticate(request)
            request.state.auth_context = auth_context
            await service.rate_limit.enforce(
                tenant_id=auth_context.tenant_id,
                user_id=auth_context.user_id,
                path=path,
            )
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (time.perf_counter() - start) * 1000.0
            extra_fields = {
                "method": method,
                "path": path,
                "duration_ms": duration_ms,
            }
            if auth_context is not None:
                extra_fields["tenant_id"] = auth_context.tenant_id
                extra_fields["user_id"] = auth_context.user_id
            LOGGER.exception(
                "request_failed",
                extra={"extra_fields": extra_fields},
            )
            REQUEST_ID_CTX.reset(token)
            raise

        duration_seconds = time.perf_counter() - start
        REQUESTS_TOTAL.labels(path=path, method=method).inc()
        REQUEST_LATENCY_SECONDS.labels(path=path, method=method).observe(duration_seconds)

        response.headers["x-request-id"] = request_id
        extra_fields = {
            "method": method,
            "path": path,
            "status_code": response.status_code,
            "duration_ms": round(duration_seconds * 1000.0, 2),
        }
        if auth_context is not None:
            extra_fields["tenant_id"] = auth_context.tenant_id
            extra_fields["user_id"] = auth_context.user_id
        LOGGER.info(
            "request_completed",
            extra={"extra_fields": extra_fields},
        )
        REQUEST_ID_CTX.reset(token)
        return response

    @app.get("/healthz", response_model=HealthResponse)
    async def healthz(service: RagFoundationService = Depends(get_service)):
        return await service.health()

    @app.get("/readyz", response_model=HealthResponse)
    async def readyz(service: RagFoundationService = Depends(get_service)):
        return await service.health()

    @app.get("/metrics")
    async def metrics():
        return metrics_response()

    @app.get("/v1/foundation/info", response_model=FoundationInfoResponse)
    async def foundation_info(service: RagFoundationService = Depends(get_service)):
        return service.foundation_info()

    @app.post("/v1/ingestion/sources", response_model=SourceRegistrationResponse)
    async def register_source(
        request: SourceRegistrationRequest,
        service: RagFoundationService = Depends(get_service),
        _auth=Depends(require_admin),
    ):
        return await service.ingestion.register_source(request)

    @app.post("/v1/ingestion/files", response_model=FileIngestResponse)
    async def ingest_file(
        tenant_id: str = Form(...),
        source_uri: str | None = Form(default=None),
        owner_dept: str | None = Form(default=None),
        access_level: int = Form(default=1),
        tags: str = Form(default=""),
        metadata_json: str = Form(default="{}"),
        file: UploadFile = File(...),
        service: RagFoundationService = Depends(get_service),
        _auth=Depends(require_admin),
    ):
        tag_list = [item.strip() for item in tags.split(",") if item.strip()]
        try:
            import json

            metadata = json.loads(metadata_json)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid metadata_json: {exc}") from exc
        request = FileIngestMetadata(
            tenant_id=tenant_id,
            source_uri=source_uri,
            owner_dept=owner_dept,
            access_level=access_level,
            tags=tag_list,
            metadata=metadata,
        )
        try:
            return await service.ingestion.ingest_file(file=file, metadata=request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/ingestion/jobs/{job_id}", response_model=IngestionJobResponse)
    async def get_ingestion_job(
        job_id: UUID,
        service: RagFoundationService = Depends(get_service),
    ):
        job = await service.ingestion.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Ingestion job not found")
        return job

    @app.post("/v1/index/sources/sync", response_model=ReindexRunResponse)
    async def sync_source(
        request: SourceSyncRequest,
        service: RagFoundationService = Depends(get_service),
        _auth=Depends(require_admin),
    ):
        try:
            return await service.freshness.sync_source(request)
        except ValueError as exc:
            message = str(exc)
            status_code = 404 if "not found" in message.lower() else 400
            raise HTTPException(status_code=status_code, detail=message) from exc

    @app.post("/v1/index/reindex", response_model=ReindexRunResponse)
    async def queue_reindex(
        request: ReindexRequest,
        service: RagFoundationService = Depends(get_service),
        _auth=Depends(require_admin),
    ):
        try:
            return await service.freshness.queue_reindex(request)
        except ValueError as exc:
            message = str(exc)
            status_code = 404 if "not found" in message.lower() else 400
            raise HTTPException(status_code=status_code, detail=message) from exc

    @app.post("/v1/retrieval/search", response_model=RetrievalResponse)
    async def retrieval_search(
        request: RetrievalRequest,
        service: RagFoundationService = Depends(get_service),
    ):
        try:
            return await service.retrieval.search(request)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.get("/v1/retrieval/evaluate", response_model=RetrievalEvalSummary)
    async def retrieval_evaluate(
        service: RagFoundationService = Depends(get_service),
        _auth=Depends(require_admin),
    ):
        return await service.retrieval_eval.compare_baseline_vs_advanced()

    @app.get("/v1/evals/rag", response_model=RagEvalSummary)
    async def rag_evaluate(
        service: RagFoundationService = Depends(get_service),
        _auth=Depends(require_admin),
    ):
        return await service.retrieval_eval.evaluate_rag()

    @app.post("/v1/context/assemble", response_model=ContextAssemblyResponse)
    async def context_assemble(
        request: ContextAssemblyRequest,
        service: RagFoundationService = Depends(get_service),
    ):
        try:
            return await service.context_builder.assemble(request)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/v1/answer/generate", response_model=AnswerGenerationResponse)
    async def answer_generate(
        request: AnswerGenerationRequest,
        service: RagFoundationService = Depends(get_service),
    ):
        try:
            return await service.generation.answer(request)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    return app


@asynccontextmanager
async def noop_lifespan(_: FastAPI):
    yield


app = create_app()
