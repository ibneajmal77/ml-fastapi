# Enterprise Copilot Architecture

This document explains the complete project using tree-level diagrams only.
Tree diagrams are easier to read because they show parent-child relationships
clearly: what belongs inside what, how requests move, and how the project is organized.

## 1. Project Purpose

```text
Enterprise Copilot
|
|-- Goal
|   |-- Build an internal enterprise AI assistant backend
|   |-- Combine chat, retrieval, tools, workflows, and safety controls
|   |-- Keep the system observable, testable, and operationally manageable
|   `-- Provide a production-shaped scaffold for real enterprise extensions
|
|-- Main user capabilities
|   |-- Normal chat responses
|   |-- SSE streaming responses
|   |-- Structured extraction-style answers
|   |-- Retrieval-grounded answers from internal documents
|   |-- Tool-assisted answers using enterprise connectors
|   |-- Multi-step workflow execution
|   `-- Admin control-plane operations
|
`-- Engineering capabilities
    |-- Azure OpenAI model routing
    |-- Redis-backed memory, cache, and event storage
    |-- Prompt versioning and A/B experiments
    |-- Learned-router training and rollback
    |-- Cost tracking and quality analytics
    `-- Monitoring, tracing, and local container runtime
```

## 2. Complete Project Tree

```text
Project1/
|
|-- app/                                  Main application source code
|   |
|   |-- main.py                           FastAPI entrypoint and HTTP routes
|   |-- service.py                        Main orchestration layer
|   |-- config.py                         Environment settings and feature flags
|   |-- schemas.py                        Pydantic request, response, and system models
|   |
|   |-- llm.py                            Azure OpenAI wrapper
|   |-- router.py                         Rule-based routing decisions
|   |-- router_learning.py                Learned router training, loading, rollback logic
|   |-- prompts.py                        Prompt registry selection
|   |-- experiments.py                    Prompt experiment assignment and outcome tracking
|   |
|   |-- memory.py                         Redis conversation memory and summarization
|   |-- context_builder.py                Token budgeting and context shaping
|   |-- retrieval.py                      Retrieval index and search logic
|   |-- ingestion.py                      Document ingestion and chunk storage
|   |-- cache.py                          Semantic cache policies and lookup/store logic
|   |
|   |-- tools.py                          Tool definitions visible to the model
|   |-- connectors.py                     Enterprise connector execution layer
|   |-- tool_security.py                  Tool validation and sanitization
|   |-- workflows.py                      Multi-step tool workflow engine
|   |
|   |-- auth.py                           Azure AD-style token verification
|   |-- guards.py                         Rate limits, budgets, and abuse controls
|   |-- safety.py                         Refusal and safety policy logic
|   |-- redaction.py                      PII masking for logs and traces
|   |-- secrets.py                        Runtime secret and Key Vault integration
|   |
|   |-- tracing.py                        Langfuse trace integration
|   |-- logging_config.py                 Structured JSON logging
|   |-- metrics.py                        Prometheus metrics definitions and endpoint response
|   |-- costs.py                          Usage and estimated cost tracking
|   |-- analytics.py                      Offline quality and operations analytics
|   |-- admin.py                          Admin service operations
|   |-- versioning.py                     Namespacing and versioned storage helpers
|   `-- __init__.py
|
|-- docs/                                 Existing documentation set
|   |
|   |-- 01-overview.md                    Product and system overview
|   |-- 02-request-flow.md                Request lifecycle walkthrough
|   |-- 03-architecture.md                High-level module ownership guide
|   |-- 04-concepts.md                    Beginner-friendly concepts
|   |-- 05-security-and-safety.md         Guardrails and trust-boundary guide
|   |-- 06-product-systems.md             Retrieval, memory, ingestion, workflows
|   |-- 07-api-guide.md                   Endpoint guide
|   |-- 08-operations.md                  Deployment and monitoring guide
|   |-- 09-quality-and-testing.md         Testing and evaluation guide
|   |-- 10-limitations.md                 Known gaps and future work
|   |-- 11-glossary.md                    Shared vocabulary
|   |-- README.md                         Reading order for docs
|   `-- ARCHITECTURE.md                   This architecture guide
|
|-- prompts/
|   |
|   `-- registry.yaml                     Prompt versions, routes, and variants
|
|-- experiments/
|   |
|   `-- registry.yaml                     Experiment configuration and weights
|
|-- evals/
|   |
|   `-- golden_dataset.yaml               Offline evaluation dataset
|
|-- data/
|   |
|   |-- router_training.jsonl             Learned-router training records
|   `-- router_eval.jsonl                 Learned-router evaluation set
|
|-- dashboards/
|   |
|   `-- cost-dashboard.json               Dashboard artifact for cost visibility
|
|-- scripts/                              Operational and ML helper scripts
|   |
|   |-- run_evals.py                      Run offline eval suite
|   |-- generate_quality_report.py        Produce quality analytics
|   |-- train_router.py                   Train learned router model
|   |-- promote_router.py                 Promote trained router candidate
|   `-- rollback_router.py                Roll back active router version
|
|-- tests/                                Automated tests
|   |
|   |-- test_api_integration.py           Non-stream API behavior tests
|   |-- test_api_streaming.py             SSE streaming behavior tests
|   |-- test_admin.py                     Admin control-plane tests
|   |-- test_cache_policy.py              Semantic cache behavior tests
|   |-- test_context_builder.py           Context shaping tests
|   |-- test_ingestion.py                 Ingestion and chunking tests
|   |-- test_logging.py                   Logging behavior tests
|   |-- test_memory_summary.py            Memory summarization tests
|   |-- test_prompts.py                   Prompt selection tests
|   |-- test_redaction.py                 PII masking tests
|   |-- test_router.py                    Rule-based routing tests
|   |-- test_router_learning.py           Learned router tests
|   |-- test_safety.py                    Safety policy tests
|   |-- test_tool_security.py             Tool sandbox tests
|   |-- test_workflows.py                 Workflow execution tests
|   |-- support.py                        Shared test helpers
|   `-- __init__.py
|
|-- ops/                                  Operations artifacts
|   |
|   |-- DEPLOYMENT.md                     Runtime and deployment notes
|   |-- prometheus/
|   |   |
|   |   `-- prometheus.yml                Prometheus scrape configuration
|   |
|   `-- grafana/
|       |
|       `-- provisioning/
|           |
|           |-- dashboards/
|           |   `-- dashboards.yml        Grafana dashboard provisioning
|           |
|           `-- datasources/
|               `-- prometheus.yml        Grafana datasource provisioning
|
|-- migrations/
|   |
|   `-- README.md                         Notes for migration-related work
|
|-- .github/
|   |
|   `-- workflows/                        GitHub automation location
|
|-- project2-rag/                         Separate sibling RAG-focused subproject
|   |-- app/                              Independent RAG application
|   |-- evals/                            RAG eval assets
|   |-- ops/                              RAG deployment assets
|   |-- tests/                            RAG tests
|   |-- Dockerfile
|   |-- docker-compose.yml
|   |-- pyproject.toml
|   `-- README.md
|
|-- Dockerfile                            App container image
|-- docker-compose.yml                    Local multi-service runtime
|-- pyproject.toml                        Python dependencies and tooling
|-- requirements.lock.txt                 Pinned dependency snapshot
|-- README.md                             Main project guide
|-- .env.example                          Example environment settings
|-- .dockerignore
`-- .gitignore
```

## 3. Runtime Architecture Tree

```text
Runtime System
|
|-- Client side
|   |
|   |-- Internal web application
|   |-- Employee chat interface
|   |-- Admin operator
|   `-- Automation or API consumer
|
|-- Public entry
|   |
|   |-- FastAPI HTTP server
|   |-- Bearer token authentication
|   |-- Request logging middleware
|   `-- SSE streaming endpoint support
|
|-- Main application process
|   |
|   |-- Request validation with Pydantic
|   |-- Auth claim extraction
|   |-- Guardrails and safety checks
|   |-- Routing and prompt selection
|   |-- Memory and retrieval assembly
|   |-- Cache lookup
|   |-- Azure OpenAI calls
|   |-- Tool-call execution when allowed
|   |-- Response assembly
|   `-- Metrics, traces, cost, and analytics events
|
|-- Core state services
|   |
|   |-- Redis
|   |   |
|   |   |-- Conversation memory
|   |   |-- Rate limiting counters
|   |   |-- Abuse-control state
|   |   |-- Semantic cache entries
|   |   |-- Retrieval chunks and metadata
|   |   |-- Experiment and router event logs
|   |   `-- Connector audit logs
|   |
|   `-- Azure OpenAI
|       |
|       |-- Chat completions
|       |-- Streaming responses
|       |-- Structured outputs
|       |-- Embeddings
|       `-- Summarization and optional eval judging
|
|-- Enterprise integration boundary
|   |
|   |-- Connector manager
|   |-- Remote enterprise APIs
|   |-- Stub mode when remote base URL is absent
|   `-- Tool sandbox around tool arguments and outputs
|
`-- Observability stack
    |
    |-- Prometheus reads /metrics
    |-- Grafana renders dashboards
    |-- Langfuse stores traces
    |-- JSON logs go to stdout
    `-- Request IDs connect logs across the stack
```

## 4. Application Layer Tree

```text
app/
|
|-- main.py
|   |
|   |-- Creates FastAPI app
|   |-- Registers lifespan startup and shutdown
|   |-- Provides request-scoped CopilotService dependency
|   |-- Verifies users through Authorization header
|   |-- Adds request ID logging middleware
|   |-- Exposes health and metrics endpoints
|   |-- Exposes chat and stream endpoints
|   `-- Exposes admin and workflow endpoints
|
|-- service.py
|   |
|   |-- Builds all major subsystems
|   |-- Runs warmup
|   |-- Orchestrates normal chat requests
|   |-- Orchestrates streaming chat requests
|   |-- Records routing, experiment, cache, cost, and trace events
|   |-- Loads memory and retrieval context
|   |-- Controls tool-enabled vs text-only vs structured paths
|   `-- Stores conversation state after responses
|
|-- config.py
|   |
|   |-- Reads environment variables from .env
|   |-- Defines auth settings
|   |-- Defines Azure OpenAI settings
|   |-- Defines Redis, cache, and retrieval settings
|   |-- Defines rate limits and token budgets
|   |-- Defines experiment and router file paths
|   `-- Defines runtime controls like warmup and worker counts
|
|-- schemas.py
|   |
|   |-- ChatRequest and ChatResponse
|   |-- StreamingChunk
|   |-- CacheEntry and usage stats
|   |-- Eval, router, and experiment models
|   |-- Connector argument schemas
|   |-- Safety and redaction payloads
|   |-- Document ingestion models
|   `-- Workflow request and result models
|
|-- llm.py
|   |
|   |-- Text completion path
|   |-- Structured output path
|   |-- Tool-calling path
|   |-- Streaming token path
|   |-- Embedding generation
|   `-- Conversation summarization
|
|-- router.py
|   |
|   |-- Rule-based route choice
|   |-- Detects tool-use style requests
|   |-- Detects structured extraction requests
|   |-- Sends small/simple chat to cheaper model
|   `-- Falls back to general chat for everything else
|
|-- router_learning.py
|   |
|   |-- Learned route prediction
|   |-- Confidence thresholding
|   |-- Training and evaluation support
|   `-- Model promotion and rollback bookkeeping
|
|-- prompts.py
|   |
|   |-- Loads prompt registry
|   |-- Selects route-specific prompt version
|   |-- Applies experiment variants
|   `-- Returns temperature and prompt metadata
|
|-- experiments.py
|   |
|   |-- Reads experiment registry
|   |-- Assigns variants
|   |-- Logs assignments
|   |-- Logs outcomes
|   `-- Evaluates experiment performance
|
|-- memory.py
|   |
|   |-- Stores recent conversation turns
|   |-- Applies TTL to conversation state
|   |-- Summarizes old history when needed
|   `-- Returns message history to orchestration
|
|-- context_builder.py
|   |
|   |-- Truncates oversized user input
|   |-- Constrains history length
|   |-- Separates trusted and untrusted context
|   `-- Protects token budgets
|
|-- retrieval.py
|   |
|   |-- Stores and searches embedded chunks
|   |-- Retrieves top relevant chunks
|   `-- Returns retrieval results for grounding
|
|-- ingestion.py
|   |
|   |-- Accepts document payloads
|   |-- Chunks document content
|   |-- Generates embeddings
|   `-- Writes chunks into retrieval storage
|
|-- cache.py
|   |
|   |-- Semantic similarity lookup
|   |-- Cache store policy
|   |-- Cache hit candidate ranking
|   `-- Route-aware cache reuse
|
|-- tools.py
|   |
|   |-- Defines tool schema exposed to the LLM
|   |-- Maps tool names to connector actions
|   |-- Builds connector execution context
|   `-- Wraps sanitized output as untrusted content
|
|-- connectors.py
|   |
|   |-- Enforces connector quotas
|   |-- Enforces connector authorization
|   |-- Writes connector audit events
|   |-- Calls remote enterprise APIs when configured
|   `-- Returns stub responses in scaffold mode
|
|-- tool_security.py
|   |
|   |-- Validates tool arguments
|   |-- Restricts dangerous tool payloads
|   `-- Sanitizes connector output before model reuse
|
|-- workflows.py
|   |
|   |-- Executes ordered tool steps
|   |-- Reuses the tool gateway
|   `-- Returns workflow step results
|
|-- auth.py
|   |
|   |-- Validates Azure AD-style bearer tokens
|   |-- Extracts user and tenant claims
|   `-- Supplies claims to request handlers
|
|-- guards.py
|   |
|   |-- Input size checks
|   |-- Token budget checks
|   |-- Rate limiting
|   `-- Abuse-burst protection
|
|-- safety.py
|   |
|   |-- Checks whether requests are allowed
|   |-- Produces refusal messages
|   `-- Sanitizes untrusted external content
|
|-- redaction.py
|   |
|   |-- Detects sensitive content patterns
|   |-- Masks text before observability sinks
|   `-- Reports redaction metadata
|
|-- secrets.py
|   |
|   |-- Loads local secrets
|   |-- Resolves Key Vault-backed secrets
|   `-- Applies runtime secret values to settings
|
|-- tracing.py
|   |
|   |-- Starts traces per request
|   |-- Records generation metadata
|   `-- Integrates with Langfuse
|
|-- logging_config.py
|   |
|   |-- Configures JSON logs
|   |-- Maintains request ID context
|   `-- Makes logs machine-friendly
|
|-- metrics.py
|   |
|   |-- Declares Prometheus counters
|   |-- Declares histograms and gauges
|   `-- Exposes metrics endpoint payload
|
|-- costs.py
|   |
|   |-- Estimates token cost by model tier
|   |-- Records cost events to Redis
|   `-- Supports cost snapshots for admins
|
|-- analytics.py
|   |
|   |-- Aggregates offline quality signals
|   |-- Builds quality reports
|   `-- Uses event streams stored in Redis
|
|-- admin.py
|   |
|   |-- Retrains learned router
|   |-- Rolls back learned router
|   |-- Updates experiment weights
|   `-- Invalidates semantic cache slices
|
`-- versioning.py
    |
    |-- Builds versioned Redis keys
    `-- Helps storage layouts evolve safely
```

## 5. Request Flow Tree

```text
Incoming Chat Request
|
|-- 1. HTTP entry
|   |
|   |-- app/main.py
|   |   |-- chat()
|   |   |   `-- Client calls POST /v1/chat
|   |   `-- chat_stream()
|   |       `-- Client calls POST /v1/chat/stream
|   |-- app/schemas.py
|   |   `-- ChatRequest
|   |       `-- FastAPI validates JSON body against this schema
|   `-- app/main.py
|       `-- require_user()
|           `-- Authorization header is read by the dependency
|
|-- 2. Identity
|   |
|   |-- app/auth.py
|   |   `-- Authenticator.require_user()
|   |       |-- Verifies bearer token
|   |       `-- Extracts raw claims
|   |-- app/auth.py
|   |   |-- Authenticator.principal_id()
|   |   |-- Authenticator.tenant_id()
|   |   `-- Authenticator.allowed_connectors()
|   |       `-- Normalizes identity and authorization fields from claims
|   `-- app/main.py
|       |-- apply_claims_context()
|       `-- apply_workflow_claims_context()
|           `-- Inject user_id, tenant_id, and allowed_connectors into request models
|
|-- 3. Middleware and logging
|   |
|   |-- app/main.py
|   |   `-- log_requests()
|   |       |-- Request ID is assigned or propagated
|   |       |-- Request timing starts
|   |       `-- Completion or failure is logged
|   `-- app/logging_config.py
|       `-- REQUEST_ID_CTX
|           `-- Request ID is stored in logging context
|
|-- 4. Guardrails
|   |
|   |-- app/service.py
|   |   |-- CopilotService.chat()
|   |   `-- CopilotService.stream_chat()
|   |       `-- Entry points that invoke guardrails
|   |-- app/guards.py
|   |   |-- BudgetGuard.validate_message()
|   |   `-- RateLimiter.check()
|   |       |-- Input budget is checked
|   |       |-- Rate limiter checks tenant and user
|   |       `-- Abuse controls can block requests
|   `-- app/context_builder.py
|       `-- ContextBuilder.truncate_user_input()
|           `-- Request may be truncated
|
|-- 5. Safety and redaction
|   |
|   |-- app/safety.py
|   |   `-- SafetyPolicy
|   |       |-- check_input()
|   |       |-- refusal_message()
|   |       `-- sanitize_external_content()
|   |           `-- Safety policy decides allow or refuse and applies untrusted-content rules
|   `-- app/redaction.py
|       `-- PiiRedactor.sanitize()
|           `-- PII is masked for safer observability
|
|-- 6. Route and prompt selection
|   |
|   |-- app/router.py
|   |   `-- RequestRouter.decide()
|   |       `-- Router chooses simple_chat, general_chat, tool_use, or structured_extraction
|   |-- app/prompts.py
|   |   `-- PromptRegistry.select()
|   |       `-- Prompt registry chooses version and variant
|   `-- app/service.py
|       `-- CopilotService._record_prompt_assignment()
|           `-- Experiment assignment is recorded
|
|-- 7. Context assembly
|   |
|   |-- app/memory.py
|   |   `-- ConversationMemory.get_messages()
|   |       `-- Conversation memory is loaded
|   |-- app/service.py
|   |   |-- CopilotService._retrieve_context()
|   |   `-- CopilotService._get_query_embedding()
|   |       |-- Retrieval search may add grounded context
|   |       `-- Query embedding may be generated
|   `-- app/context_builder.py
|       `-- ContextBuilder.constrain_history()
|           `-- Context builder constrains size and trust boundaries
|
|-- 8. Semantic cache
|   |
|   |-- app/cache.py
|   |   |-- SemanticCache.lookup()
|   |   `-- SemanticCache.store()
|   |       `-- Similar prior answers are checked and reusable answers are stored
|   `-- app/service.py
|       `-- CopilotService._lookup_cache()
|           |-- Cache hit may return immediately
|           `-- Cache miss continues to model execution
|
|-- 9. Model execution
|   |
|   `-- app/llm.py
|       |-- AzureOpenAIService.complete_text()
|       |-- AzureOpenAIService.complete_structured()
|       `-- AzureOpenAIService.complete_with_tools()
|           `-- Text, structured, and tool-enabled paths
|
|-- 10. Tool loop when enabled
|   |
|   |-- app/llm.py
|   |   `-- AzureOpenAIService.complete_with_tools()
|   |       `-- Model requests tool call
|   |-- app/tool_security.py
|   |   `-- ToolSandbox.validate_call()
|   |       `-- Tool sandbox validates arguments
|   |-- app/connectors.py
|   |   `-- ConnectorManager.invoke()
|   |       `-- Connector manager authorizes and executes connector
|   |-- app/tool_security.py
|   |   `-- ToolSandbox.sanitize_output()
|   |       `-- Output is sanitized
|   `-- app/tools.py
|       `-- ToolGateway.execute()
|           |-- Output is marked untrusted
|           `-- Model receives tool result for final answer generation
|
|-- 11. Response finalization
|   |
|   |-- app/memory.py
|   |   |-- ConversationMemory.append_messages()
|   |   `-- ConversationMemory.summarize_if_needed()
|   |       `-- Memory is updated
|   |-- app/costs.py
|   |   |-- CostTracker.estimate()
|   |   `-- CostTracker.record()
|   |       `-- Cost is estimated and recorded
|   |-- app/service.py
|   |   `-- CopilotService._store_cache()
|   |       `-- Cache may store reusable answer
|   |-- app/tracing.py and app/metrics.py
|   |   `-- TraceClient.record_generation() and Prometheus counters
|   |       `-- Trace and metrics are written
|   `-- app/main.py
|       |-- chat()
|       `-- chat_stream()
|           `-- JSON response or SSE chunks are returned
|
`-- 12. Post-request analytics
    |
    |-- app/service.py
    |   |-- CopilotService._record_experiment_outcome()
    |   |-- CopilotService._record_router_event()
    |   `-- CopilotService._lookup_cache()
    |       `-- Experiment, router, and cache events are stored
    `-- app/analytics.py
        `-- OfflineAnalytics.build_quality_report()
            `-- Quality analytics can consume these later
```

## 6. Chat And Streaming Tree

```text
Chat Serving Modes
|
|-- POST /v1/chat
|   |
|   |-- app/main.py
|   |   `-- chat()
|   |       `-- HTTP endpoint
|   |-- app/service.py
|   |   `-- CopilotService.chat()
|   |       |-- Runs full orchestration pipeline
|   |       `-- Waits for full answer
|   `-- app/schemas.py
|       `-- ChatResponse
|           `-- Returns ChatResponse JSON
|
`-- POST /v1/chat/stream
    |
    |-- app/main.py
    |   `-- chat_stream()
    |       `-- Streams partial output using text/event-stream
    |-- app/service.py
    |   |-- CopilotService.stream_chat()
    |   `-- CopilotService._sse()
    |       |-- Runs the same safety, routing, context, and cache logic
    |       |-- Emits token chunks
    |       |-- Can emit tool_result chunks
    |       |-- Ends with done chunk
    |       `-- Emits error chunk on failure
```

## 7. Routing And Prompt Selection Tree

```text
Routing System
|
|-- Rule-based router
|   |
|   `-- app/router.py
|       `-- RequestRouter._rule_decision()
|           |-- Looks for structure-oriented keywords
|           |-- Looks for tool-oriented keywords
|           |-- Checks message length
|           `-- Chooses small vs large deployment
|
|-- Learned router
|   |
|   |-- app/router.py
|   |   `-- RequestRouter._load_learned_model()
|   |       `-- Loads model from models/router.joblib path
|   `-- app/router_learning.py
|       `-- LearnedRouterModel.predict()
|           |-- Predicts route and confidence
|           `-- Only overrides rules when confidence passes threshold
|
|-- Possible routes
|   |
|   |-- simple_chat
|   |   `-- small model, no tools, lower cost
|   |-- general_chat
|   |   `-- large model, no tools
|   |-- structured_extraction
|   |   `-- large model, structured output path
|   `-- tool_use
|       `-- large model, tool loop enabled
|
`-- Prompt selection
    |
    `-- app/prompts.py and app/service.py
        |-- PromptRegistry.select()
        `-- CopilotService._record_prompt_assignment()
            |-- Reads prompts/registry.yaml
            |-- Chooses route-specific prompt version
            |-- Applies experiment variant weights
            |-- Returns prompt temperature
            `-- Records assignment metrics and events
```

## 8. Memory, Retrieval, And Cache Tree

```text
Knowledge And Context Systems
|
|-- Memory
|   |
|   `-- app/memory.py
|       `-- ConversationMemory
|           |-- Stores recent chat turns in Redis
|           |-- Uses session_id and user_id
|           |-- Applies TTL expiration
|           |-- Summarizes older turns when history grows
|           `-- Keeps follow-up conversations coherent
|
|-- Retrieval
|   |
|   |-- app/ingestion.py
|   |   `-- DocumentIngestionService.ingest()
|   |       `-- Document ingestion splits content into chunks
|   |-- app/llm.py
|   |   `-- AzureOpenAIService.embed_text()
|   |       |-- Azure embeddings are generated for chunks
|   |       `-- Retrieval search embeds the query
|   |-- app/retrieval.py
|   |   `-- RetrievalIndex.search()
|   |       `-- Top chunks are returned
|   `-- app/service.py
|       `-- CopilotService._retrieve_context()
|           `-- Chunks are added to context as sanitized untrusted text
|
|-- Semantic cache
|   |
|   `-- app/cache.py
|       `-- SemanticCache
|           |-- Uses similarity threshold
|           |-- Matches by tenant, user, route, model, and prompt version
|           |-- Avoids repeating expensive generations
|           `-- Only stores responses allowed by cache policy
|
`-- Context builder
    |
    `-- app/context_builder.py
        `-- ContextBuilder
            |-- Limits input size
            |-- Limits retrieval context size
            |-- Limits tool context size
            |-- Constrains history depth
            `-- Preserves trust boundaries between sources
```

## 9. Tool And Connector Tree

```text
Tooling System
|
|-- Tool surface exposed to model
|   |
|   |-- calendar_lookup
|   |-- enterprise_search
|   |-- crm_lookup
|   |-- directory_lookup
|   |-- ticket_lookup
|   `-- email_draft
|
|-- Tool gateway
|   |
|   `-- app/tools.py
|       `-- ToolGateway
|           |-- definitions
|           |-- _connector_mapping()
|           `-- execute()
|               `-- Publishes JSON schemas, maps tool names, builds connector context, and returns sanitized output
|
|-- Tool security
|   |
|   `-- app/tool_security.py
|       `-- ToolSandbox
|           |-- validate_call()
|           |-- ToolSpec
|           `-- sanitize_output()
|               `-- Validates tool calls, marks PII-sensitive fields, sanitizes output, and supports trust-boundary wrapping
|
|-- Connector manager
|   |
|   `-- app/connectors.py
|       `-- ConnectorManager.invoke()
|           |-- Enforces per-connector quotas
|           |-- Checks whether user is allowed to use connector
|           |-- Writes audit records to Redis
|           |-- Calls remote enterprise APIs with request metadata
|           `-- Falls back to stub responses in scaffold mode
|
`-- Why this matters
    |
    |-- Retrieval gives stored knowledge
    |-- Tools give fresh system data
    |-- Connectors isolate enterprise integration complexity
    `-- Security controls prevent the model from touching systems freely
```

## 10. Security, Safety, And Guardrails Tree

```text
Defensive Layers
|
|-- Authentication
|   |
|   `-- app/auth.py
|       `-- Authenticator.require_user()
|           |-- Bearer token verification
|           |-- User and tenant claims extraction
|           `-- Optional auth disablement for local/dev mode
|
|-- Authorization
|   |
|   |-- app/connectors.py
|   |   `-- ConnectorManager._authorize()
|   |       `-- Connector allow-list checks
|   |-- app/main.py
|   |   |-- apply_claims_context()
|   |   `-- apply_workflow_claims_context()
|   |       `-- Tenant-aware execution
|   `-- app/auth.py
|       `-- Authenticator.ensure_admin()
|           `-- Admin endpoint protection path
|
|-- Request guards
|   |
|   |-- app/guards.py
|   |   `-- RateLimiter.check()
|   |       |-- Requests per minute
|   |       |-- Requests per 10 seconds
|   |       |-- Abuse burst threshold
|   |       `-- Temporary block window
|   `-- app/guards.py
|       `-- BudgetGuard.validate_message()
|           `-- Max input character and token budgets
|
|-- Safety policy
|   |
|   `-- app/safety.py
|       `-- SafetyPolicy
|           |-- check_input()
|           |-- refusal_message()
|           `-- sanitize_external_content()
|               `-- Evaluates whether the request is allowed, produces refusal metadata, and sanitizes untrusted content
|
|-- Redaction
|   |
|   `-- app/redaction.py
|       `-- PiiRedactor.sanitize()
|           |-- Masks sensitive content before logs
|           |-- Masks sensitive content before traces
|           `-- Returns redaction details for observability
|
|-- Secret handling
|   |
|   |-- app/config.py
|   |   `-- Settings
|   |       `-- Local environment loading
|   `-- app/secrets.py
|       `-- SecretProvider
|           |-- initialize()
|           |-- apply_runtime_secrets()
|           `-- Optional Azure Key Vault resolution and runtime secret application before service startup
|
`-- Trust-boundary rule
    |
    |-- User input is untrusted
    |-- Retrieved text is untrusted
    |-- Tool output is untrusted
    `-- Only system prompts and application logic are trusted instructions
```

## 11. Admin, Experiments, And Quality Tree

```text
Control Plane
|
|-- Admin endpoints
|   |
|   `-- app/main.py
|       |-- cost_snapshot()
|       |-- experiments_snapshot()
|       |-- record_experiment_outcome()
|       |-- evaluate_experiment()
|       |-- quality_report()
|       |-- ingest_document()
|       |-- retrain_router()
|       |-- rollback_router()
|       |-- update_experiment()
|       `-- invalidate_cache()
|           `-- Admin endpoint handlers
|
|-- Experiment system
|   |
|   `-- app/experiments.py
|       `-- ExperimentRegistry
|           |-- Reads experiments/registry.yaml
|           |-- Assigns prompt variants
|           |-- Stores assignments
|           |-- Stores outcomes
|           `-- Supports experiment evaluation
|
|-- Router learning system
|   |
|   `-- app/router_learning.py
|       |-- RouterTrainer.load_records()
|       |-- RouterTrainer.evaluate()
|       |-- RouterTrainer.train()
|       `-- RouterRegistry.rollback()
|           `-- Reads datasets, trains, evaluates, and supports rollback
|
|-- Offline eval system
|   |
|   |-- scripts/run_evals.py
|   |   `-- Runs scripted evaluation
|   `-- evals/golden_dataset.yaml
|       |-- Reads evals/golden_dataset.yaml
|       |-- Can use optional LLM-as-judge
|       `-- Feeds quality reporting
|
`-- Analytics
    |
    `-- app/analytics.py
        `-- OfflineAnalytics.build_quality_report()
            |-- Builds quality report
            |-- Aggregates operational event streams
            |-- Helps compare prompt and route outcomes
            `-- Supports engineering iteration loops
```

## 12. Data And Storage Tree

```text
Project Data Surfaces
|
|-- Redis live state
|   |
|   |-- Conversation memory keys
|   |-- Rate-limit counters
|   |-- Abuse-block counters
|   |-- Cache entries and cache events
|   |-- Retrieval chunk records
|   |-- Router decision events
|   |-- Experiment assignments and outcomes
|   |-- Connector audit events
|   `-- Cost tracking events
|
|-- File-based configuration
|   |
|   |-- prompts/registry.yaml
|   |-- experiments/registry.yaml
|   |-- .env or secret sources
|   `-- requirements.lock.txt
|
|-- File-based evaluation assets
|   |
|   |-- evals/golden_dataset.yaml
|   |-- data/router_training.jsonl
|   `-- data/router_eval.jsonl
|
`-- Generated or operational artifacts
    |
    |-- dashboards/cost-dashboard.json
    |-- models/router.joblib expected output path
    |-- models/router_registry.json expected registry path
    `-- Grafana and Prometheus provisioning files
```

## 13. Docker And Local Runtime Tree

```text
Local Runtime
|
|-- Dockerfile
|   |
|   |-- Builds application container
|   |-- Installs Python dependencies
|   `-- Starts the FastAPI service
|
|-- docker-compose.yml
|   |
|   |-- copilot
|   |   |-- FastAPI application
|   |   `-- Port 8000
|   |-- redis
|   |   `-- Port 6379
|   |-- prometheus
|   |   `-- Port 9090
|   `-- grafana
|       `-- Port 3000
|
|-- Startup behavior
|   |
|   `-- app/service.py
|       `-- lifespan()
|           |-- Lifespan creates settings and secret provider
|           |-- Redis client is initialized
|           |-- CopilotService is composed
|           `-- Optional embedding warmup runs
|
`-- Common local commands
    |
    |-- uvicorn app.main:app --reload
    |-- docker compose up --build
    `-- open /healthz or /metrics for quick verification
```

## 14. Observability Tree

```text
Observability
|
|-- Health
|   |
|   `-- app/main.py
|       `-- healthcheck()
|           `-- GET /healthz basic process liveness check
|
|-- Metrics
|   |
|   |-- app/main.py
|   |   `-- metrics()
|   |       `-- GET /metrics
|   `-- app/metrics.py
|       |-- REQUEST_COUNTER
|       |-- REQUEST_LATENCY
|       |-- ROUTER_DECISIONS
|       |-- PROMPT_VARIANT_ASSIGNMENT
|       |-- CACHE_LOOKUPS
|       |-- CACHE_HITS
|       |-- CACHE_POLICY_DECISIONS
|       `-- ESTIMATED_COST
|           `-- Request counters, latency histograms, router counters, prompt counters, cache counters, and cost counters
|
|-- Logs
|   |
|   |-- app/logging_config.py
|   |   `-- configure_logging()
|   |       `-- JSON structured logs
|   `-- app/main.py and app/service.py
|       |-- log_requests()
|       `-- CopilotService.chat()
|           |-- request_completed events
|           |-- request_failed events
|           `-- chat_completed events
|
|-- Traces
|   |
|   `-- app/tracing.py
|       `-- TraceClient
|           |-- trace_request()
|           |-- record_generation()
|           |-- Prompt and route metadata
|           |-- Usage and cost metadata
|           `-- Generation payload recording
|
`-- Dashboards
    |
    |-- Prometheus scrape config in ops/prometheus/
    |-- Grafana provisioning in ops/grafana/
    `-- Cost dashboard artifact in dashboards/
```

## 15. Testing And Quality Tree

```text
Quality System
|
|-- Unit and module tests
|   |
|   |-- Routing tests
|   |-- Safety tests
|   |-- Redaction tests
|   |-- Prompt tests
|   |-- Context builder tests
|   |-- Cache policy tests
|   |-- Tool security tests
|   |-- Workflow tests
|   `-- Memory summarization tests
|
|-- Integration tests
|   |
|   |-- API request/response tests
|   |-- Streaming tests
|   `-- Admin endpoint tests
|
|-- Offline evaluation
|   |
|   |-- Golden dataset runner
|   |-- Optional LLM judge path
|   `-- Generated quality report artifacts
|
`-- Learned-router quality loop
    |
    |-- Train on router_training.jsonl
    |-- Evaluate on router_eval.jsonl
    |-- Promote only after acceptable metrics
    `-- Roll back when needed
```

## 16. How To Extend The System

```text
Add A New Enterprise Capability
|
|-- 1. Decide the capability type
|   |
|   |-- Plain chat improvement?
|   |-- Retrieval-backed feature?
|   |-- New tool connector?
|   |-- New workflow?
|   `-- New admin control?
|
|-- 2. Update schema layer
|   |
|   `-- app/schemas.py
|
|-- 3. Update orchestration path
|   |
|   `-- app/service.py
|
|-- 4. If it needs prompting
|   |
|   `-- prompts/registry.yaml
|
|-- 5. If it needs routing logic
|   |
|   |-- app/router.py
|   `-- optionally app/router_learning.py assets
|
|-- 6. If it needs retrieval
|   |
|   |-- app/ingestion.py
|   `-- app/retrieval.py
|
|-- 7. If it needs a tool
|   |
|   |-- app/tools.py
|   |-- app/connectors.py
|   `-- app/tool_security.py
|
|-- 8. If it needs workflow support
|   |
|   `-- app/workflows.py
|
|-- 9. Add tests
|   |
|   `-- tests/
|
`-- 10. Add observability
    |
    |-- metrics
    |-- logs
    |-- traces
    `-- admin or eval support if the feature is important
```

## 17. Final Mental Model

```text
Project Mental Model
|
|-- HTTP and auth belong in main.py
|-- Orchestration belongs in service.py
|-- Input and output contracts belong in schemas.py
|-- Provider-specific model code belongs in llm.py
|-- Route choice belongs in router.py
|-- Prompt choice belongs in prompts.py
|-- Conversation continuity belongs in memory.py
|-- Knowledge grounding belongs in retrieval.py and ingestion.py
|-- Tool execution belongs in tools.py and connectors.py
|-- Defensive controls belong in guards.py, safety.py, redaction.py, and auth.py
|-- Operations visibility belongs in metrics.py, tracing.py, logging_config.py, and costs.py
|-- Admin control belongs in admin.py
`-- Quality improvement belongs in tests, evals, analytics, and router learning
```

If you remember only one thing, remember this:

```text
HTTP -> Service -> Guardrails -> Route/Prompt -> Memory/Retrieval/Cache -> LLM/Tools -> Observability
```

That is the main architecture path used throughout this project.
