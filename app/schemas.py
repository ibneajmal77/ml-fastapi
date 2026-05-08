from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    name: str | None = None


class ChatRequest(BaseModel):
    user_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    message: str = Field(min_length=1)
    stream: bool = False
    use_tools: bool = True
    tenant_id: str = "default-tenant"
    allowed_connectors: list[str] = Field(default_factory=list)
    retrieval_query: str | None = None


class UsageStats(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatResponse(BaseModel):
    route: str
    model: str
    answer: str
    router_source: str = "rules"
    cache_hit: bool = False
    prompt_version: str = "default"
    prompt_variant: str = "default"
    experiment: str = "default"
    estimated_cost_usd: float = 0.0
    tool_results: list[dict[str, Any]] = Field(default_factory=list)
    usage: UsageStats = Field(default_factory=UsageStats)
    safety: dict[str, Any] = Field(default_factory=dict)
    retrieval_results: list[dict[str, Any]] = Field(default_factory=list)


class StreamingChunk(BaseModel):
    type: Literal["token", "tool_result", "done", "error"]
    content: str | None = None
    route: str | None = None
    model: str | None = None
    data: dict[str, Any] | None = None


class CacheEntry(BaseModel):
    route: str
    model: str
    answer: str
    prompt_version: str
    prompt_variant: str
    corpus_version: str = "local-v1"
    usage: UsageStats = Field(default_factory=UsageStats)
    estimated_cost_usd: float = 0.0
    tool_results: list[dict[str, Any]] = Field(default_factory=list)


class PromptSelection(BaseModel):
    route: str
    system_prompt: str
    version: str
    variant: str
    experiment: str = "default"
    temperature: float = 0.0


class EvalCase(BaseModel):
    id: str
    route: str
    input: str
    expected_keywords: list[str] = Field(default_factory=list)
    disallowed_keywords: list[str] = Field(default_factory=list)


class EvalResult(BaseModel):
    case_id: str
    passed: bool
    score: float
    details: str
    judge_score: float | None = None
    judge_reasoning: str | None = None


class RouterTrainingRecord(BaseModel):
    message: str
    route: str
    use_tools: bool = False
    outcome_score: float = 1.0


class ExperimentAssignment(BaseModel):
    experiment: str
    route: str
    variant: str
    user_id: str
    session_id: str


class ExperimentOutcome(BaseModel):
    experiment: str
    route: str
    variant: str
    user_id: str
    session_id: str
    score: float = Field(ge=0.0, le=1.0)
    latency_ms: float = Field(ge=0.0)
    success: bool = True
    notes: str | None = None


class RouterPromotionRecord(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    version: str
    model_path: str
    eval_accuracy: float
    promoted_at: str
    status: Literal["candidate", "active", "rolled_back"]


class ConnectorAuditEvent(BaseModel):
    connector: str
    action: str
    user_id: str
    tenant_id: str
    allowed: bool
    reason: str


class CalendarLookupArgs(BaseModel):
    date: str


class SearchArgs(BaseModel):
    query: str


class CrmLookupArgs(BaseModel):
    account_name: str


class DirectoryLookupArgs(BaseModel):
    employee_name: str


class TicketLookupArgs(BaseModel):
    ticket_id: str


class EmailDraftArgs(BaseModel):
    recipient: str
    subject: str
    intent: str


class ConnectorContext(BaseModel):
    user_id: str
    tenant_id: str
    allowed_connectors: list[str] = Field(default_factory=list)
    principal_id: str = ""
    request_id: str = ""


class StructuredAnswer(BaseModel):
    answer: str
    citations: list[str] = Field(default_factory=list)
    follow_up: str | None = None


class JudgeVerdict(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    reasoning: str
    passed: bool


class SafetyDecision(BaseModel):
    allowed: bool
    category: str = "allow"
    reason: str = ""
    redactions: list[str] = Field(default_factory=list)


class SanitizedContent(BaseModel):
    text: str
    redactions: list[str] = Field(default_factory=list)


class TrustBoundaryPayload(BaseModel):
    source: Literal["user", "tool", "retrieval", "memory"]
    label: str
    content: str


class DocumentIngestRequest(BaseModel):
    document_id: str
    title: str
    content: str
    source: str = "manual"
    tags: list[str] = Field(default_factory=list)
    allowed_principals: list[str] = Field(default_factory=list)


class DocumentChunk(BaseModel):
    document_id: str
    chunk_id: str
    title: str
    content: str
    source: str
    tags: list[str] = Field(default_factory=list)
    allowed_principals: list[str] = Field(default_factory=list)


class RetrievalResult(BaseModel):
    document_id: str
    chunk_id: str
    title: str
    content: str
    score: float
    source: str


class WorkflowStep(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class WorkflowRequest(BaseModel):
    user_id: str
    tenant_id: str = "default-tenant"
    session_id: str
    allowed_connectors: list[str] = Field(default_factory=list)
    principal_id: str = ""
    steps: list[WorkflowStep] = Field(default_factory=list)


class WorkflowResult(BaseModel):
    completed: bool
    steps: list[dict[str, Any]] = Field(default_factory=list)


class ExperimentUpdateRequest(BaseModel):
    route: str
    variant_weights: dict[str, float] = Field(default_factory=dict)


class CacheInvalidateRequest(BaseModel):
    tenant_id: str
    user_id: str | None = None
    route: str | None = None
