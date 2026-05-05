from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ComponentStatus(BaseModel):
    name: str
    ok: bool
    detail: str


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    components: list[ComponentStatus]


class FoundationInfoResponse(BaseModel):
    project: str
    stage: str
    description: str
    next_goals: list[str]


IngestionJobStatus = Literal["queued", "parsing", "completed", "failed", "unchanged", "registered"]
SourceStatus = Literal["active", "pending", "indexed", "stale", "deleted", "failed"]


class SourceRegistrationRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    source_type: Literal["url", "sharepoint", "s3", "gcs", "confluence", "manual"]
    source_uri: str = Field(min_length=1, max_length=2048)
    display_name: str = Field(min_length=1, max_length=255)
    mime_type: str | None = Field(default=None, max_length=255)
    owner_dept: str | None = Field(default=None, max_length=128)
    access_level: int = Field(default=1, ge=0, le=10)
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)


class SourceRegistrationResponse(BaseModel):
    job_id: UUID
    source_id: UUID
    status: IngestionJobStatus
    detail: str


class SourceRecord(BaseModel):
    source_id: UUID
    tenant_id: str
    source_type: str
    source_uri: str
    display_name: str
    mime_type: str | None = None
    owner_dept: str | None = None
    access_level: int
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)
    last_seen_sha256: str | None = None
    status: SourceStatus
    last_indexed_at: datetime | None = None
    next_check_at: datetime | None = None
    deleted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class FileIngestMetadata(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    source_type: Literal["upload"] = "upload"
    source_uri: str | None = Field(default=None, max_length=2048)
    owner_dept: str | None = Field(default=None, max_length=128)
    access_level: int = Field(default=1, ge=0, le=10)
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)


class DocumentRecord(BaseModel):
    document_id: UUID
    source_id: UUID | None = None
    tenant_id: str
    source_type: str
    source_uri: str | None = None
    display_name: str
    mime_type: str | None = None
    sha256: str
    parse_provider: str
    text_length: int
    owner_dept: str | None = None
    access_level: int
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ChunkingSummary(BaseModel):
    strategy: str
    parent_chunk_count: int
    child_chunk_count: int
    avg_child_chars: int


class ChunkRecord(BaseModel):
    chunk_id: UUID
    document_id: UUID
    tenant_id: str
    parent_chunk_id: UUID | None = None
    chunk_level: Literal["parent", "child"]
    chunk_index: int
    text: str
    text_length: int
    start_char: int
    end_char: int
    strategy: str
    metadata: dict[str, str] = Field(default_factory=dict)
    created_at: datetime


class EmbeddingSummary(BaseModel):
    provider: str
    model: str
    version: str
    chunk_count: int
    dimensions: int
    multilingual: bool


class RetrievalFilters(BaseModel):
    owner_dept: str | None = None
    source_uri: str | None = None
    tags: list[str] = Field(default_factory=list)
    chunk_level: Literal["parent", "child"] | None = None
    embedding_version: str | None = None


class RetrievalRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    user_clearance: int = Field(default=1, ge=0, le=10)
    user_departments: list[str] = Field(default_factory=list)
    query: str = Field(min_length=1, max_length=4000)
    mode: Literal["dense", "keyword", "hybrid"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=100)
    dense_top_k: int | None = Field(default=None, ge=1, le=200)
    keyword_top_k: int | None = Field(default=None, ge=1, le=200)
    use_multi_query: bool = False
    use_hyde: bool = False
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)


class RetrievalHit(BaseModel):
    chunk_id: UUID
    document_id: UUID
    tenant_id: str
    chunk_level: Literal["parent", "child"]
    chunk_index: int
    text: str
    source_uri: str | None = None
    owner_dept: str | None = None
    access_level: int
    tags: list[str] = Field(default_factory=list)
    strategy: str
    embedding_version: str | None = None
    dense_score: float | None = None
    keyword_score: float | None = None
    fused_score: float | None = None
    rerank_score: float | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class RerankSummary(BaseModel):
    applied: bool
    provider: str
    model: str | None = None
    candidate_count: int = 0
    returned_count: int = 0
    fallback_used: bool = False
    cache_hit: bool = False
    latency_ms: float | None = None
    estimated_cost_usd: float = 0.0


class RetrievalResponse(BaseModel):
    tenant_id: str
    query: str
    mode: Literal["dense", "keyword", "hybrid"]
    top_k: int
    hits: list[RetrievalHit]
    rerank: RerankSummary | None = None
    advanced: dict[str, object] | None = None
    cache_hit: bool = False


class RetrievalEvalCase(BaseModel):
    query: str
    tenant_id: str
    user_clearance: int = Field(default=1, ge=0, le=10)
    user_departments: list[str] = Field(default_factory=list)
    expected_chunk_ids: list[UUID] = Field(default_factory=list)
    mode: Literal["dense", "keyword", "hybrid"] = "hybrid"
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)


class RetrievalEvalSummary(BaseModel):
    baseline_hit_rate: float
    advanced_hit_rate: float
    baseline_avg_hits: float
    advanced_avg_hits: float
    case_count: int


class GoldenRetrievalHit(BaseModel):
    chunk_id: UUID
    document_id: UUID
    tenant_id: str
    chunk_level: Literal["parent", "child"] = "child"
    chunk_index: int = 0
    text: str
    source_uri: str | None = None
    owner_dept: str | None = None
    access_level: int = 1
    tags: list[str] = Field(default_factory=list)
    strategy: str = "golden_stub"
    embedding_version: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class RagEvalCase(BaseModel):
    case_id: str = Field(min_length=1, max_length=128)
    query: str = Field(min_length=1, max_length=4000)
    tenant_id: str = Field(min_length=1, max_length=128)
    user_clearance: int = Field(default=1, ge=0, le=10)
    user_departments: list[str] = Field(default_factory=list)
    mode: Literal["dense", "keyword", "hybrid"] = "hybrid"
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)
    history: list["ConversationTurn"] = Field(default_factory=list)
    expected_chunk_ids: list[UUID] = Field(default_factory=list)
    expected_answer_contains: list[str] = Field(default_factory=list)
    unacceptable_answer_contains: list[str] = Field(default_factory=list)
    expected_not_found: bool = False
    stub_hits: list[GoldenRetrievalHit] = Field(default_factory=list)


class RagEvalCaseResult(BaseModel):
    case_id: str
    query: str
    grounded: bool
    faithfulness: float
    answer_relevance: float
    context_precision_at_k: float
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    answer: str


class RagEvalSummary(BaseModel):
    case_count: int
    pass_rate: float
    avg_faithfulness: float
    avg_answer_relevance: float
    avg_context_precision_at_k: float
    thresholds: dict[str, float]
    passed: bool
    results: list[RagEvalCaseResult] = Field(default_factory=list)


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ContextAssemblyRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    user_clearance: int = Field(default=1, ge=0, le=10)
    user_departments: list[str] = Field(default_factory=list)
    query: str = Field(min_length=1, max_length=4000)
    retrieval: RetrievalRequest
    history: list[ConversationTurn] = Field(default_factory=list)


class SourceAttribution(BaseModel):
    citation_id: str
    chunk_id: UUID
    document_id: UUID
    source_uri: str | None = None
    owner_dept: str | None = None
    chunk_level: Literal["parent", "child"]


class ContextAssemblyResponse(BaseModel):
    query: str
    retrieval_mode: Literal["dense", "keyword", "hybrid"]
    packed_context: str
    packed_history: str
    citations: list[SourceAttribution]
    context_tokens_used: int
    history_tokens_used: int
    response_tokens_reserved: int
    total_budget_tokens: int
    compressed_chunk_count: int


class AnswerGenerationRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    user_clearance: int = Field(default=1, ge=0, le=10)
    user_departments: list[str] = Field(default_factory=list)
    query: str = Field(min_length=1, max_length=4000)
    retrieval: RetrievalRequest
    history: list[ConversationTurn] = Field(default_factory=list)
    stream: bool = False


class AnswerGenerationResponse(BaseModel):
    answer: str
    citations: list[SourceAttribution]
    grounded: bool
    model: str
    context: ContextAssemblyResponse


class IngestionJobResponse(BaseModel):
    job_id: UUID
    tenant_id: str
    status: IngestionJobStatus
    source_id: UUID | None = None
    document_id: UUID | None = None
    source_uri: str | None = None
    file_name: str | None = None
    sha256: str | None = None
    parser_used: str | None = None
    detail: str
    metadata: dict[str, str] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class FileIngestResponse(BaseModel):
    job: IngestionJobResponse
    document: DocumentRecord | None = None
    chunking: ChunkingSummary | None = None
    embedding: EmbeddingSummary | None = None


class SourceSyncRequest(BaseModel):
    source_id: UUID
    tenant_id: str = Field(min_length=1, max_length=128)
    content: str | None = Field(default=None, max_length=2_000_000)
    mime_type: str | None = Field(default="text/plain", max_length=255)
    deleted: bool = False
    metadata: dict[str, str] = Field(default_factory=dict)


class ReindexRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    source_id: UUID | None = None
    full_reindex: bool = False


class ReindexRunResponse(BaseModel):
    run_id: UUID
    tenant_id: str
    source_id: UUID | None = None
    mode: Literal["incremental", "full", "delete_cleanup"]
    status: Literal["queued", "running", "completed", "failed"]
    detail: str
    created_at: datetime
    updated_at: datetime


RagEvalCase.model_rebuild()
