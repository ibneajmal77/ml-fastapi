from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "enterprise-rag-assistant"
    environment: str = "local"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = 8080
    app_version: str = "0.1.0"

    postgres_dsn: str = "postgresql://rag:rag@localhost:5432/ragdb"
    postgres_connect_timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    postgres_statement_timeout_ms: int = Field(default=5000, ge=100, le=60000)

    redis_url: str = "redis://localhost:6379/0"
    redis_health_timeout_seconds: float = Field(default=2.0, ge=0.1, le=10.0)
    cache_namespace: str = "rag-v1"
    enable_retrieval_cache: bool = True
    retrieval_cache_ttl_seconds: int = Field(default=300, ge=1, le=86400)
    enable_rerank_cache: bool = True
    rerank_cache_ttl_seconds: int = Field(default=1800, ge=1, le=86400)
    enable_langfuse: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    tracing_sample_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    enable_auth: bool = False
    auth_allowed_tenants: list[str] = Field(default_factory=list)
    auth_admin_roles: list[str] = Field(default_factory=lambda: ["rag-admin"])
    dev_default_tenant_id: str = "tenant-dev"
    dev_default_user_id: str = "developer"
    dev_default_roles: list[str] = Field(default_factory=lambda: ["rag-admin"])
    enable_key_vault: bool = False
    azure_key_vault_url: str = ""
    azure_key_vault_secret_names: list[str] = Field(default_factory=list)
    rate_limit_requests_per_minute: int = Field(default=120, ge=1, le=100000)
    rate_limit_burst_per_10_seconds: int = Field(default=30, ge=1, le=10000)
    abuse_block_seconds: int = Field(default=300, ge=1, le=86400)
    circuit_breaker_failure_threshold: int = Field(default=5, ge=1, le=100)
    circuit_breaker_reset_seconds: int = Field(default=60, ge=1, le=3600)

    request_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    enable_unstructured_api: bool = False
    unstructured_api_url: str = ""
    unstructured_api_key: str = ""
    enable_azure_docintel: bool = False
    azure_docintel_endpoint: str = ""
    azure_docintel_api_key: str = ""
    ingestion_max_file_bytes: int = Field(default=20 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    ingestion_default_access_level: int = Field(default=1, ge=0, le=10)
    chunking_strategy: str = "recursive"
    parent_chunk_size: int = Field(default=1800, ge=200, le=10000)
    parent_chunk_overlap: int = Field(default=200, ge=0, le=2000)
    child_chunk_size: int = Field(default=500, ge=100, le=4000)
    child_chunk_overlap: int = Field(default=75, ge=0, le=1000)
    semantic_sentence_window: int = Field(default=5, ge=1, le=20)
    max_chunks_per_document: int = Field(default=500, ge=1, le=5000)
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_embedding_deployment: str = "text-embedding-3-large"
    azure_openai_multilingual_embedding_deployment: str = ""
    enable_multilingual_embeddings: bool = False
    embedding_version: str = "text-embedding-3-large-v1"
    multilingual_embedding_version: str = "multilingual-e5-large-v1"
    embedding_dimensions: int = Field(default=3072, ge=1, le=10000)
    multilingual_embedding_dimensions: int = Field(default=1024, ge=1, le=10000)
    embedding_batch_size: int = Field(default=16, ge=1, le=256)
    embedding_timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)
    embedding_max_retries: int = Field(default=3, ge=0, le=10)
    enable_local_embedding_fallback: bool = True
    embedding_estimated_cost_per_1k_tokens_usd: float = Field(default=0.00013, ge=0.0, le=1.0)
    retrieval_default_top_k: int = Field(default=5, ge=1, le=100)
    retrieval_dense_top_k: int = Field(default=10, ge=1, le=200)
    retrieval_keyword_top_k: int = Field(default=10, ge=1, le=200)
    retrieval_rrf_k: int = Field(default=60, ge=1, le=500)
    retrieval_keyword_language: str = "english"
    enable_reranker: bool = True
    cohere_api_key: str = ""
    cohere_rerank_model: str = "rerank-v3.5"
    rerank_candidate_count: int = Field(default=20, ge=1, le=100)
    rerank_top_n: int = Field(default=5, ge=1, le=50)
    rerank_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    rerank_max_retries: int = Field(default=2, ge=0, le=10)
    rerank_estimated_cost_per_request_usd: float = Field(default=0.0035, ge=0.0, le=1.0)
    azure_openai_chat_deployment: str = "gpt-4o"
    enable_multi_query_retrieval: bool = True
    multi_query_count: int = Field(default=3, ge=1, le=10)
    enable_hyde_retrieval: bool = True
    hyde_max_chars: int = Field(default=800, ge=100, le=4000)
    retrieval_eval_dataset_path: str = "evals/retrieval_eval.json"
    rag_eval_dataset_path: str = "evals/rag_golden_dataset.json"
    eval_faithfulness_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    eval_answer_relevance_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    eval_context_precision_threshold: float = Field(default=0.60, ge=0.0, le=1.0)
    eval_pass_rate_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    context_max_tokens: int = Field(default=2000, ge=100, le=16000)
    history_max_tokens: int = Field(default=500, ge=0, le=8000)
    response_max_tokens: int = Field(default=200, ge=1, le=4000)
    compression_target_chars: int = Field(default=700, ge=100, le=4000)
    context_parent_boost: bool = True
    approximate_chars_per_token: int = Field(default=4, ge=1, le=10)
    answer_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    answer_not_found_message: str = "Not found in the provided context."
    generation_prompt_cost_per_1k_tokens_usd: float = Field(default=0.005, ge=0.0, le=5.0)
    generation_completion_cost_per_1k_tokens_usd: float = Field(default=0.015, ge=0.0, le=5.0)
    enable_background_indexing: bool = True
    background_index_poll_seconds: float = Field(default=30.0, ge=1.0, le=3600.0)
    full_reindex_interval_hours: int = Field(default=168, ge=1, le=720)
    source_recheck_interval_minutes: int = Field(default=1440, ge=1, le=10080)


@lru_cache
def get_settings() -> Settings:
    return Settings()
