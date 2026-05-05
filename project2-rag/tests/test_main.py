from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.cache import RedisClient
from app.chunking import Chunker
from app.config import Settings
from app.context_builder import ContextBuilderService
from app.embeddings import EmbeddingService
from app.generation import AnswerGenerationService
from app.main import create_app, get_service, noop_lifespan
from app.query_expansion import QueryExpansionService
from app.rerank import RerankerService
from app.retrieval_eval import RagEvaluator
from app.schemas import (
    AnswerGenerationResponse,
    ChunkingSummary,
    EmbeddingSummary,
    FileIngestResponse,
    FoundationInfoResponse,
    HealthResponse,
    IngestionJobResponse,
    ContextAssemblyResponse,
    RagEvalCaseResult,
    RagEvalSummary,
    ReindexRunResponse,
    RetrievalEvalSummary,
    RetrievalResponse,
    RetrievalHit,
    SourceAttribution,
    SourceRegistrationResponse,
)
from app.tracing import TraceManager


class FakeService:
    async def health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="enterprise-rag-assistant",
            environment="test",
            components=[],
        )

    def foundation_info(self) -> FoundationInfoResponse:
        return FoundationInfoResponse(
            project="Project 2: Enterprise RAG Knowledge Assistant",
            stage="Foundation + Ingestion + Embeddings + Storage + Retrieval + Freshness + Evaluation + Observability + Performance + Hardening",
            description="foundation test",
            next_goals=["Ingestion"],
        )

    class ingestion:
        @staticmethod
        async def register_source(_request):
            return SourceRegistrationResponse(
                job_id=uuid4(),
                source_id=uuid4(),
                status="registered",
                detail="Source registered successfully",
            )

        @staticmethod
        async def ingest_file(*, file, metadata):
            now = datetime.now(timezone.utc)
            job = IngestionJobResponse(
                job_id=uuid4(),
                tenant_id=metadata.tenant_id,
                status="completed",
                source_uri=metadata.source_uri,
                file_name=file.filename,
                sha256="abc123",
                parser_used="local_fallback",
                detail="Document parsed and stored",
                metadata={},
                created_at=now,
                updated_at=now,
            )
            return FileIngestResponse(
                job=job,
                document=None,
                chunking=ChunkingSummary(
                    strategy="recursive",
                    parent_chunk_count=1,
                    child_chunk_count=2,
                    avg_child_chars=21,
                ),
                embedding=EmbeddingSummary(
                    provider="local_fallback",
                    model="text-embedding-3-large",
                    version="text-embedding-3-large-v1",
                    chunk_count=3,
                    dimensions=3072,
                    multilingual=False,
                ),
            )

        @staticmethod
        async def get_job(job_id):
            now = datetime.now(timezone.utc)
            return IngestionJobResponse(
                job_id=job_id,
                tenant_id="tenant-1",
                status="completed",
                detail="Document parsed and stored",
                metadata={},
                created_at=now,
                updated_at=now,
            )

    class retrieval:
        @staticmethod
        async def search(request):
            return RetrievalResponse(
                tenant_id=request.tenant_id,
                query=request.query,
                mode=request.mode,
                top_k=request.top_k,
                hits=[
                    RetrievalHit(
                        chunk_id=uuid4(),
                        document_id=uuid4(),
                        tenant_id=request.tenant_id,
                        chunk_level="child",
                        chunk_index=0,
                        text="Travel expenses require receipts.",
                        source_uri="upload://travel-policy",
                        owner_dept="hr",
                        access_level=1,
                        tags=["travel"],
                        strategy="recursive_child",
                        embedding_version="text-embedding-3-large-v1",
                        dense_score=0.91,
                        keyword_score=0.8 if request.mode != "dense" else None,
                        fused_score=0.05 if request.mode == "hybrid" else None,
                        rerank_score=0.98,
                        metadata={},
                    )
                ],
                rerank={
                    "applied": True,
                    "provider": "cohere",
                    "model": "rerank-v3.5",
                    "candidate_count": 1,
                    "returned_count": 1,
                    "fallback_used": False,
                    "latency_ms": 123.4,
                    "estimated_cost_usd": 0.0035,
                },
                advanced={
                    "multi_query_used": request.use_multi_query,
                    "multi_query_variants": [request.query, f"{request.query} policy"],
                    "hyde_used": request.use_hyde,
                    "hyde_query": "Hypothetical document passage",
                    "baseline_candidate_count": 1,
                    "advanced_candidate_count": 2,
                    "deduped_candidate_count": 1,
                },
            )

    class retrieval_eval:
        @staticmethod
        async def compare_baseline_vs_advanced():
            return RetrievalEvalSummary(
                baseline_hit_rate=0.5,
                advanced_hit_rate=1.0,
                baseline_avg_hits=1.0,
                advanced_avg_hits=1.0,
                case_count=2,
            )

        @staticmethod
        async def evaluate_rag():
            return RagEvalSummary(
                case_count=2,
                pass_rate=1.0,
                avg_faithfulness=0.95,
                avg_answer_relevance=0.92,
                avg_context_precision_at_k=0.75,
                thresholds={
                    "faithfulness": 0.85,
                    "answer_relevance": 0.75,
                    "context_precision_at_k": 0.6,
                    "pass_rate": 0.85,
                },
                passed=True,
                results=[
                    RagEvalCaseResult(
                        case_id="travel-receipts",
                        query="What is required for travel expense reimbursement?",
                        grounded=True,
                        faithfulness=0.95,
                        answer_relevance=0.92,
                        context_precision_at_k=1.0,
                        passed=True,
                        reasons=[],
                        answer="Travel expense reimbursement requires itemized receipts.",
                    )
                ],
            )

    class context_builder:
        @staticmethod
        async def assemble(request):
            return ContextAssemblyResponse(
                query=request.query,
                retrieval_mode=request.retrieval.mode,
                packed_context="[C1] source=upload://travel-policy level=child\nTravel expenses require receipts.",
                packed_history="USER: summarize travel policy",
                citations=[],
                context_tokens_used=20,
                history_tokens_used=6,
                response_tokens_reserved=200,
                total_budget_tokens=2700,
                compressed_chunk_count=0,
            )

    class generation:
        @staticmethod
        async def answer(request):
            context = await FakeService.context_builder.assemble(request)  # type: ignore[arg-type]
            return AnswerGenerationResponse(
                answer="Travel expenses require receipts.",
                citations=[],
                grounded=True,
                model="gpt-4o",
                context=context,
            )

    class freshness:
        @staticmethod
        async def sync_source(request):
            now = datetime.now(timezone.utc)
            return ReindexRunResponse(
                run_id=uuid4(),
                tenant_id=request.tenant_id,
                source_id=request.source_id,
                mode="delete_cleanup" if request.deleted else "incremental",
                status="completed",
                detail="Source sync completed",
                created_at=now,
                updated_at=now,
            )

        @staticmethod
        async def queue_reindex(request):
            now = datetime.now(timezone.utc)
            return ReindexRunResponse(
                run_id=uuid4(),
                tenant_id=request.tenant_id,
                source_id=request.source_id,
                mode="full" if request.full_reindex else "incremental",
                status="completed",
                detail="Reindex queued",
                created_at=now,
                updated_at=now,
            )


def test_health_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    with TestClient(app) as client:
        response = client.get("/healthz")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "enterprise-rag-assistant"


def test_foundation_info_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    with TestClient(app) as client:
        response = client.get("/v1/foundation/info")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["stage"] == "Foundation + Ingestion + Embeddings + Storage + Retrieval + Freshness + Evaluation + Observability + Performance + Hardening"
    assert "project" in body


def test_source_registration_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    payload = {
        "tenant_id": "tenant-1",
        "source_type": "manual",
        "source_uri": "https://example.com/policy",
        "display_name": "Travel Policy",
        "access_level": 2,
        "tags": ["hr", "travel"],
        "metadata": {"region": "us"},
    }
    with TestClient(app) as client:
        response = client.post("/v1/ingestion/sources", json=payload)
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "registered"
    assert "job_id" in body


def test_file_ingest_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    with TestClient(app) as client:
        response = client.post(
            "/v1/ingestion/files",
            data={
                "tenant_id": "tenant-1",
                "source_uri": "upload://travel-policy",
                "owner_dept": "hr",
                "access_level": "2",
                "tags": "hr,travel",
                "metadata_json": "{\"region\":\"us\"}",
            },
            files={"file": ("travel-policy.txt", b"Travel expenses policy", "text/plain")},
        )
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["job"]["status"] == "completed"
    assert body["job"]["file_name"] == "travel-policy.txt"
    assert body["chunking"]["child_chunk_count"] == 2
    assert body["embedding"]["version"] == "text-embedding-3-large-v1"


def test_get_ingestion_job_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    job_id = uuid4()
    with TestClient(app) as client:
        response = client.get(f"/v1/ingestion/jobs/{job_id}")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == str(job_id)
    assert body["status"] == "completed"


def test_source_sync_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    payload = {
        "tenant_id": "tenant-1",
        "source_id": str(uuid4()),
        "content": "Updated travel reimbursement rules",
        "mime_type": "text/plain",
        "metadata": {"refresh_reason": "daily-sync"},
    }
    with TestClient(app) as client:
        response = client.post("/v1/index/sources/sync", json=payload)
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["tenant_id"] == "tenant-1"
    assert body["mode"] == "incremental"
    assert body["status"] == "completed"


def test_reindex_queue_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    payload = {"tenant_id": "tenant-1", "full_reindex": True}
    with TestClient(app) as client:
        response = client.post("/v1/index/reindex", json=payload)
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["tenant_id"] == "tenant-1"
    assert body["mode"] == "full"
    assert body["status"] == "completed"


def test_retrieval_search_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    payload = {
        "tenant_id": "tenant-1",
        "user_clearance": 1,
        "user_departments": ["hr"],
        "query": "travel reimbursement receipts",
        "mode": "hybrid",
        "top_k": 3,
        "use_multi_query": True,
        "use_hyde": True,
        "filters": {"owner_dept": "hr", "tags": ["travel"]},
    }
    with TestClient(app) as client:
        response = client.post("/v1/retrieval/search", json=payload)
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "hybrid"
    assert body["top_k"] == 3
    assert len(body["hits"]) == 1
    assert body["hits"][0]["tenant_id"] == "tenant-1"
    assert body["rerank"]["applied"] is True
    assert body["advanced"]["multi_query_used"] is True
    assert body["advanced"]["hyde_used"] is True


def test_retrieval_search_rejects_unauthorized_department_filter():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    payload = {
        "tenant_id": "tenant-1",
        "user_clearance": 1,
        "user_departments": ["finance"],
        "query": "travel reimbursement receipts",
        "mode": "hybrid",
        "top_k": 3,
        "filters": {"owner_dept": "hr"},
    }
    with TestClient(app) as client:
        response = client.post("/v1/retrieval/search", json=payload)
    app.dependency_overrides.clear()

    assert response.status_code == 403


def test_retrieval_eval_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    with TestClient(app) as client:
        response = client.get("/v1/retrieval/evaluate")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["baseline_hit_rate"] == 0.5
    assert body["advanced_hit_rate"] == 1.0


def test_rag_eval_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    with TestClient(app) as client:
        response = client.get("/v1/evals/rag")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["passed"] is True
    assert body["avg_faithfulness"] == 0.95
    assert body["results"][0]["case_id"] == "travel-receipts"


def test_context_assemble_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    payload = {
        "tenant_id": "tenant-1",
        "user_clearance": 1,
        "user_departments": ["hr"],
        "query": "travel reimbursement receipts",
        "retrieval": {
            "tenant_id": "tenant-1",
            "user_clearance": 1,
            "user_departments": ["hr"],
            "query": "travel reimbursement receipts",
            "mode": "hybrid",
            "top_k": 3,
        },
        "history": [{"role": "user", "content": "summarize travel policy"}],
    }
    with TestClient(app) as client:
        response = client.post("/v1/context/assemble", json=payload)
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["retrieval_mode"] == "hybrid"
    assert body["context_tokens_used"] > 0
    assert "Travel expenses require receipts." in body["packed_context"]


def test_answer_generate_endpoint():
    app = create_app(noop_lifespan)
    app.dependency_overrides[get_service] = lambda: FakeService()
    payload = {
        "tenant_id": "tenant-1",
        "user_clearance": 1,
        "user_departments": ["hr"],
        "query": "travel reimbursement receipts",
        "retrieval": {
            "tenant_id": "tenant-1",
            "user_clearance": 1,
            "user_departments": ["hr"],
            "query": "travel reimbursement receipts",
            "mode": "hybrid",
            "top_k": 3,
        },
        "history": [{"role": "user", "content": "summarize travel policy"}],
    }
    with TestClient(app) as client:
        response = client.post("/v1/answer/generate", json=payload)
    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["grounded"] is True
    assert "Travel expenses require receipts." in body["answer"]


def test_recursive_chunker_creates_parent_and_child_chunks():
    settings = Settings(
        chunking_strategy="recursive",
        parent_chunk_size=80,
        parent_chunk_overlap=10,
        child_chunk_size=30,
        child_chunk_overlap=5,
    )
    chunker = Chunker(settings)
    text = (
        "Travel policy allows meal reimbursement. Employees must keep receipts. "
        "Hotel bookings require manager approval. Flights should be economy unless approved."
    )

    result = chunker.chunk(text)

    assert len(result.parents) >= 1
    assert len(result.children) >= len(result.parents)
    assert all(chunk.chunk_level == "parent" for chunk in result.parents)
    assert all(chunk.parent_index is not None for chunk in result.children)


def test_semantic_chunker_uses_sentence_windows():
    settings = Settings(
        chunking_strategy="semantic",
        semantic_sentence_window=2,
        parent_chunk_size=120,
        child_chunk_size=50,
        child_chunk_overlap=10,
    )
    chunker = Chunker(settings)
    text = (
        "Sentence one explains policy. Sentence two explains reimbursement. "
        "Sentence three explains approval. Sentence four explains exceptions."
    )

    result = chunker.chunk(text)

    assert len(result.parents) >= 2
    assert all(chunk.strategy == "semantic" for chunk in result.parents)


def test_embedding_service_batches_and_uses_local_fallback():
    settings = Settings(
        azure_openai_endpoint="",
        azure_openai_api_key="",
        enable_local_embedding_fallback=True,
        embedding_batch_size=2,
        embedding_dimensions=8,
    )
    service = EmbeddingService(settings)

    import asyncio

    result = asyncio.run(service.embed_chunks(["alpha", "beta", "gamma"]))

    assert result.provider == "local_fallback"
    assert result.dimensions == 8
    assert len(result.vectors) == 3
    assert all(len(vector) == 8 for vector in result.vectors)


def test_cache_key_is_stable_for_same_payload():
    settings = Settings(cache_namespace="rag-test")
    cache = RedisClient(settings)

    left = cache.make_key("retrieval", {"query": "travel", "top_k": 5, "tags": ["hr"]})
    right = cache.make_key("retrieval", {"tags": ["hr"], "top_k": 5, "query": "travel"})

    assert left == right


def test_reranker_fallback_when_client_is_unconfigured():
    settings = Settings(
        enable_reranker=True,
        cohere_api_key="",
        rerank_top_n=2,
    )
    reranker = RerankerService(settings, TraceManager(settings), RedisClient(settings))
    hits = [
        RetrievalHit(
            chunk_id=uuid4(),
            document_id=uuid4(),
            tenant_id="tenant-1",
            chunk_level="child",
            chunk_index=0,
            text="First hit",
            source_uri=None,
            owner_dept="hr",
            access_level=1,
            tags=[],
            strategy="recursive_child",
            embedding_version="text-embedding-3-large-v1",
            metadata={},
        ),
        RetrievalHit(
            chunk_id=uuid4(),
            document_id=uuid4(),
            tenant_id="tenant-1",
            chunk_level="child",
            chunk_index=1,
            text="Second hit",
            source_uri=None,
            owner_dept="hr",
            access_level=1,
            tags=[],
            strategy="recursive_child",
            embedding_version="text-embedding-3-large-v1",
            metadata={},
        ),
    ]

    import asyncio

    result = asyncio.run(reranker.rerank(query="query", hits=hits, top_n=1))

    assert len(result.hits) == 1
    assert result.summary.applied is True
    assert result.summary.fallback_used is True
    assert result.summary.cache_hit is False


def test_query_expansion_service_heuristics():
    settings = Settings(
        azure_openai_endpoint="",
        azure_openai_api_key="",
        enable_multi_query_retrieval=True,
        multi_query_count=3,
        enable_hyde_retrieval=True,
        hyde_max_chars=120,
    )
    service = QueryExpansionService(settings)

    import asyncio

    variants = asyncio.run(service.multi_query("travel expense approval"))
    hyde = asyncio.run(service.hyde_document("travel expense approval"))

    assert len(variants) >= 1
    assert variants[0] == "travel expense approval"
    assert "travel expense approval" in hyde.lower()


def test_context_builder_compresses_long_text():
    class RetrievalStub:
        async def search(self, _request):
            return RetrievalResponse(
                tenant_id="tenant-1",
                query="query",
                mode="hybrid",
                top_k=1,
                hits=[
                    RetrievalHit(
                        chunk_id=uuid4(),
                        document_id=uuid4(),
                        tenant_id="tenant-1",
                        chunk_level="child",
                        chunk_index=0,
                        text="word " * 400,
                        source_uri="upload://policy",
                        owner_dept="hr",
                        access_level=1,
                        tags=[],
                        strategy="recursive_child",
                        metadata={},
                    )
                ],
            )

    class PostgresStub:
        async def fetch_chunks_by_ids(self, **_kwargs):
            return []

    settings = Settings(
        context_max_tokens=2000,
        history_max_tokens=200,
        response_max_tokens=100,
        compression_target_chars=120,
        approximate_chars_per_token=4,
    )
    builder = ContextBuilderService(RetrievalStub(), PostgresStub(), settings, TraceManager(settings))

    import asyncio

    response = asyncio.run(
        builder.assemble(
            type("Request", (), {
                "tenant_id": "tenant-1",
                "user_clearance": 1,
                "user_departments": ["hr"],
                "query": "query",
                "retrieval": type("RetrievalReq", (), {
                    "mode": "hybrid",
                    "model_copy": lambda self, update: self,
                })(),
                "history": [],
            })()
        )
    )

    assert response.compressed_chunk_count == 1


def test_answer_generation_service_heuristic_fallback():
    class ContextBuilderStub:
        async def assemble(self, _request):
            return ContextAssemblyResponse(
                query="query",
                retrieval_mode="hybrid",
                packed_context="[C1] source=upload://policy level=child\nTravel expenses require receipts.",
                packed_history="",
                citations=[
                    SourceAttribution(
                        citation_id="C1",
                        chunk_id=uuid4(),
                        document_id=uuid4(),
                        source_uri="upload://policy",
                        owner_dept="hr",
                        chunk_level="child",
                    )
                ],
                context_tokens_used=10,
                history_tokens_used=0,
                response_tokens_reserved=100,
                total_budget_tokens=500,
                compressed_chunk_count=0,
            )

    settings = Settings(
        azure_openai_endpoint="",
        azure_openai_api_key="",
        answer_not_found_message="Not found in the provided context.",
    )
    service = AnswerGenerationService(ContextBuilderStub(), settings, TraceManager(settings))

    import asyncio

    response = asyncio.run(
        service.answer(
            type(
                "AnswerReq",
                (),
                {
                    "tenant_id": "tenant-1",
                    "user_clearance": 1,
                    "user_departments": ["hr"],
                    "query": "query",
                    "retrieval": None,
                    "history": [],
                },
            )()
        )
    )

    assert response.grounded is True
    assert "Travel expenses require receipts." in response.answer


def test_rag_evaluator_offline_dataset_gate_passes():
    dataset_path = Path(__file__).resolve().parents[1] / "evals" / "rag_golden_dataset.json"
    settings = Settings(
        rag_eval_dataset_path=str(dataset_path),
        eval_faithfulness_threshold=0.85,
        eval_answer_relevance_threshold=0.75,
        eval_context_precision_threshold=0.6,
        eval_pass_rate_threshold=0.85,
    )
    evaluator = RagEvaluator(settings)

    import asyncio

    summary = asyncio.run(evaluator.evaluate_rag())

    assert summary.passed is True
    assert summary.case_count == 3
    assert summary.avg_faithfulness >= 0.85
