from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "enterprise-copilot"
    environment: str = "local"
    log_level: str = "INFO"
    port: int = 8000

    enable_auth: bool = False
    azure_ad_tenant_id: str = ""
    azure_ad_audience: str = ""
    azure_ad_issuer: str = ""
    azure_ad_jwks_ttl_seconds: int = 3600
    admin_user_ids: list[str] = Field(default_factory=list)
    admin_roles: list[str] = Field(default_factory=list)
    admin_groups: list[str] = Field(default_factory=list)

    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_chat_deployment: str = "gpt-4o"
    azure_openai_small_chat_deployment: str = "gpt-4o-mini"
    azure_openai_embedding_deployment: str = "text-embedding-3-small"
    llm_circuit_breaker_failure_threshold: int = Field(default=5, ge=1)
    llm_circuit_breaker_reset_seconds: int = Field(default=60, ge=1)

    enable_key_vault: bool = False
    azure_key_vault_url: str = ""
    key_vault_secret_prefix: str = ""

    redis_url: str = "redis://localhost:6379/0"
    memory_ttl_seconds: int = 86400
    memory_max_turns: int = 10
    requests_per_minute: int = 60
    requests_per_10_seconds: int = 20
    max_input_chars: int = 12000
    max_input_tokens: int = 6000
    enable_input_truncation: bool = True
    truncate_input_tokens: int = 5000
    max_tool_context_tokens: int = 2000
    max_retrieval_context_tokens: int = 2500
    abuse_burst_threshold: int = 100
    abuse_block_seconds: int = 900

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    enable_semantic_cache: bool = False
    enable_tool_calls: bool = True
    semantic_cache_similarity_threshold: float = Field(default=0.92, ge=0.0, le=1.0)
    semantic_cache_ttl_seconds: int = 3600
    semantic_cache_corpus_version: str = "local-v1"
    semantic_cache_max_candidates: int = 25
    prompt_registry_path: str = "prompts/registry.yaml"
    prompt_experiment_salt: str = "enterprise-copilot"
    cost_input_per_1k_large: float = 0.005
    cost_output_per_1k_large: float = 0.015
    cost_input_per_1k_small: float = 0.0006
    cost_output_per_1k_small: float = 0.0024
    router_model_path: str = "models/router.joblib"
    router_training_dataset: str = "data/router_training.jsonl"
    router_eval_dataset: str = "data/router_eval.jsonl"
    router_registry_path: str = "models/router_registry.json"
    experiment_registry_path: str = "experiments/registry.yaml"
    enable_learned_router: bool = False
    enable_llm_judge: bool = False
    eval_pass_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    eval_judge_model: str = "gpt-4o"
    enable_safety_policy: bool = True
    enterprise_api_base_url: str = ""
    enterprise_api_audience: str = ""
    connector_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    web_concurrency: int = 2
    uvicorn_workers: int = 2
    enable_warmup: bool = True
    warmup_chat_message: str = "health check"
    request_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
