# Endpoint Request -> Response Cycle

This file explains, in easy words, how each API endpoint in this project works.

There are **2 FastAPI apps** inside this repo:

1. `app/main.py` -> **Enterprise Copilot**
2. `project2-rag/app/main.py` -> **Enterprise RAG Assistant**

---

## 1. Common Request Flow Patterns

Before looking at each endpoint, it helps to understand the common flow both apps use.

### 1.1 Enterprise Copilot common flow

For most Copilot endpoints, the request goes through these steps:

1. The HTTP request reaches FastAPI in `app/main.py`.
2. The `log_requests` middleware runs first.
3. A request ID is taken from `x-request-id` header, or a new one is created.
4. The middleware measures request time and logs method, path, status code, and duration.
5. If the endpoint uses `Depends(require_user)`, the app checks the `Authorization` header.
6. If auth is disabled, the app uses a local dev user.
7. If auth is enabled, the JWT bearer token is decoded and validated against Azure AD settings.
8. FastAPI validates the request body against a Pydantic schema if the endpoint expects JSON or form data.
9. The endpoint function gets the shared `CopilotService` object from `request.app.state.service`.
10. The endpoint calls the relevant service method.
11. That service may talk to Redis, Azure OpenAI, experiment registry files, retrieval storage, or workflow tools.
12. The endpoint returns a JSON response, or in one case an SSE stream.
13. The middleware adds `x-request-id` to the response and logs completion.

### 1.2 Enterprise RAG common flow

For most RAG endpoints, the request goes through these steps:

1. The HTTP request reaches FastAPI in `project2-rag/app/main.py`.
2. The `log_requests` middleware runs first.
3. A request ID is created or reused from `x-request-id`.
4. For all paths except `/healthz`, `/readyz`, and `/metrics`, the middleware authenticates the caller.
5. The authentication result is saved in `request.state.auth_context`.
6. The middleware also applies rate limiting per `tenant_id + user_id + path`.
7. FastAPI validates the body, path params, query params, form fields, and uploaded files.
8. The endpoint gets the shared `RagFoundationService` from `request.app.state.service`.
9. Some endpoints also require admin role checks through `require_admin`.
10. The endpoint calls the relevant ingestion, retrieval, freshness, context, generation, or evaluation service.
11. The service talks to PostgreSQL, Redis, Azure OpenAI, parser services, rerankers, or evaluation datasets.
12. The endpoint returns a structured JSON response.
13. Middleware logs the request result and returns `x-request-id`.

### 1.3 Auto-generated docs endpoints

Both FastAPI apps also expose the default docs endpoints unless disabled:

- `GET /openapi.json`
- `GET /docs`
- `GET /redoc`

Their flow is simple:

1. FastAPI receives the request.
2. Middleware runs and logs it.
3. FastAPI itself generates the OpenAPI schema or docs HTML.
4. The response is returned.

These are framework-generated endpoints, not custom business logic endpoints.

---

## 2. Enterprise Copilot Endpoints

Source: `app/main.py`

## 2.1 `GET /healthz`

What happens:

1. Request reaches `healthcheck()` in `app/main.py`.
2. No auth is required.
3. No body validation is needed.
4. The handler immediately returns `{"status": "ok"}`.
5. Middleware logs the request and adds `x-request-id`.

Response:

- Simple health JSON showing the API process is up.

## 2.2 `GET /metrics`

What happens:

1. Request reaches `metrics()` in `app/main.py`.
2. No auth is required.
3. The handler calls `metrics_response()` from `app.metrics`.
4. That returns Prometheus-style metrics data collected during app usage.
5. Middleware logs the request and adds `x-request-id`.

Response:

- Metrics payload for monitoring.

## 2.3 `POST /v1/chat`

What happens:

1. Request reaches `chat()` in `app/main.py`.
2. FastAPI validates the JSON body into `ChatRequest`.
3. `require_user()` checks the bearer token unless auth is disabled.
4. The auth claims are merged into the request:
   - `tenant_id` may be replaced from token claim `tid`
   - `allowed_connectors` may be replaced from token claim `connectors`
5. The endpoint calls `CopilotService.chat(...)`.
6. Inside `chat()`:
   - the message is checked against size and token limits
   - safety policy checks whether the prompt is allowed
7. If safety blocks the input:
   - the service returns a refusal response immediately
   - no model call is made
8. If allowed:
   - PII redaction sanitizes the message
   - input may be truncated to fit token budget
   - rate limiting is checked in Redis for `tenant_id + user_id`
9. The router decides which route to use:
   - `simple_chat`
   - `general_chat`
   - `structured_extraction`
   - `tool_use`
10. The router decision is recorded in Redis for analytics.
11. Prompt selection chooses prompt version and experiment variant.
12. The experiment assignment is recorded in Redis.
13. Conversation history is loaded from Redis memory.
14. History is trimmed to fit context limits.
15. Retrieval context is attempted:
   - query embedding is created
   - retrieval index in Redis is searched for top matching chunks
   - matching chunks are added as extra system context
16. Semantic cache lookup is attempted:
   - uses tenant, user, route, model, prompt version, prompt variant, query, and embedding
17. If cache hit:
   - cached answer is returned immediately
   - experiment outcome is recorded as success
18. If cache miss:
   - tracing span starts
   - the chosen LLM path runs:
     - tool-calling path if route allows tools
     - structured parsing path if route expects structured output
     - plain text generation otherwise
19. If tool calling is used:
   - model asks for tool(s)
   - `ToolGateway.execute(...)` runs them
   - tool results are fed back to the model
   - model produces final answer
20. After answer generation:
   - user and assistant messages are saved to Redis memory
   - old conversation may be summarized
   - usage cost is estimated
   - cost totals are recorded in Redis
   - response object is built
   - response may be stored in semantic cache
   - trace output is recorded
   - experiment outcome is recorded
   - metrics counters are updated
21. Endpoint returns the `ChatResponse`.
22. Middleware logs and adds `x-request-id`.

Response:

- Route used
- Model used
- Final answer
- Cache hit or miss
- Prompt version and experiment info
- Estimated cost
- Tool results if any
- Usage stats
- Safety info
- Retrieval results if any

## 2.4 `POST /v1/chat/stream`

What happens:

1. Request reaches `chat_stream()` in `app/main.py`.
2. FastAPI validates JSON into `ChatRequest`.
3. Auth is checked through `require_user()`.
4. Claims are merged into request like `/v1/chat`.
5. Endpoint returns a `StreamingResponse` with media type `text/event-stream`.
6. The actual work happens inside `CopilotService.stream_chat(...)`.
7. The early steps are almost the same as `/v1/chat`:
   - budget check
   - safety check
   - redaction
   - truncation
   - rate limiting
   - route decision
   - prompt selection
   - experiment assignment logging
   - conversation history loading
   - retrieval lookup
   - semantic cache lookup
8. If safety blocks the input:
   - one SSE `done` event is sent with refusal content
   - stream ends
9. If cache hits:
   - one SSE `done` event is sent with cached answer and metadata
   - stream ends
10. If cache misses:
   - the service starts generation
11. If tool-calling route is used:
   - model may call tools
   - each tool result is sent as `tool_result` SSE event
   - final answer is sent as a `token` event
12. If normal text streaming is used:
   - tokens are streamed from Azure OpenAI
   - each token is sent as a `token` SSE event
13. When generation finishes:
   - all tokens are joined into final answer
   - memory is updated
   - cost may be estimated and stored
   - semantic cache may be written
   - experiment outcome is recorded
   - metrics are updated
14. One final SSE `done` event is sent with summary metadata.
15. If an exception happens during streaming:
   - one SSE `error` event is sent
16. Middleware still logs the HTTP request itself.

Response:

- Server-Sent Events stream
- Event types can include `token`, `tool_result`, `done`, or `error`

## 2.5 `GET /v1/admin/costs`

What happens:

1. Request reaches `cost_snapshot()` in `app/main.py`.
2. Auth is required.
3. Endpoint gets `CopilotService`.
4. It calls `service.costs.snapshot()`.
5. `CostTracker.snapshot()` reads 3 Redis hashes:
   - cost totals by user
   - cost totals by route
   - cost totals by model
6. Values are converted to floats.
7. The combined snapshot is returned.

Response:

- JSON with `users`, `routes`, and `models` cost totals.

## 2.6 `GET /v1/admin/experiments`

What happens:

1. Request reaches `experiments_snapshot()`.
2. Auth is required.
3. Endpoint calls 3 experiment service methods:
   - `list_experiments()`
   - `recent_assignments()`
   - `recent_outcomes()`
4. `list_experiments()` returns the experiment registry loaded from YAML file.
5. `recent_assignments()` reads recent assignment rows from Redis list `experiments:assignments`.
6. `recent_outcomes()` reads recent outcome rows from Redis list `experiments:outcomes`.
7. The endpoint combines all three into one response.

Response:

- Registry config from YAML
- Recent experiment assignments
- Recent experiment outcomes

## 2.7 `POST /v1/admin/experiments/outcomes`

What happens:

1. Request reaches `record_experiment_outcome()`.
2. FastAPI validates JSON into `ExperimentOutcome`.
3. Auth is required.
4. Endpoint calls `service.experiments.log_outcome(outcome)`.
5. The outcome is serialized and pushed into Redis list `experiments:outcomes`.
6. Endpoint returns `{"status": "recorded"}`.

Response:

- Confirms the outcome was stored.

## 2.8 `GET /v1/admin/experiments/{route}/evaluation`

What happens:

1. Request reaches `evaluate_experiment(route)`.
2. Path parameter `route` is extracted.
3. Auth is required.
4. Endpoint calls `service.experiments.evaluate_experiment(route)`.
5. The experiment service:
   - loads route config from registry
   - reads all experiment outcomes from Redis
   - keeps only rows for that route and experiment name
   - groups outcomes by variant
6. For each variant it calculates:
   - count
   - success rate
   - average score
   - average latency
7. It chooses a winner using:
   - highest success rate
   - then highest score
   - then lower latency
8. It compares winner stats to guardrails from config:
   - minimum success rate
   - maximum latency
9. It returns a recommendation such as:
   - `promote_winner`
   - `keep_control`
   - `stop_experiment`
   - `insufficient_data`

Response:

- Experiment evaluation summary for that route.

## 2.9 `GET /v1/admin/quality-report`

What happens:

1. Request reaches `quality_report()`.
2. Auth is required.
3. Endpoint calls `service.analytics.build_quality_report()`.
4. Analytics service reads Redis lists:
   - `router:decisions`
   - `cache:events`
   - `experiments:assignments`
5. It calculates:
   - number of router events
   - average confidence for learned router decisions
   - number of cache events
   - cache hit rate
   - number of experiment assignments
6. The report JSON is returned.

Response:

- Lightweight operational quality summary from Redis event logs.

## 2.10 `POST /v1/admin/documents/ingest`

What happens:

1. Request reaches `ingest_document()`.
2. FastAPI validates JSON into `DocumentIngestRequest`.
3. Auth is required.
4. Tenant ID is taken from auth claims, falling back to `"default-tenant"`.
5. Endpoint calls `service.ingestion.ingest(tenant_id, request)`.
6. `DocumentIngestionService.ingest(...)`:
   - splits document content into paragraphs
   - creates a chunk ID for each paragraph
   - builds `DocumentChunk` objects
7. For each chunk:
   - the embedding service creates an embedding through Azure OpenAI
8. All chunk embeddings and chunk payloads are stored in the Redis-based retrieval index.
9. The service returns the number of chunks added.
10. Endpoint returns:
   - `status: ingested`
   - chunk count

Response:

- Confirmation that the document was chunked and indexed for retrieval.

## 2.11 `POST /v1/workflows/run`

What happens:

1. Request reaches `run_workflow()`.
2. FastAPI validates JSON into `WorkflowRequest`.
3. Auth is required.
4. Tenant ID and allowed connectors are overwritten from auth claims when present.
5. Endpoint calls `service.workflows.run(workflow_request)`.
6. `WorkflowEngine.run(...)`:
   - creates a lightweight internal `ChatRequest` context
   - loops through each workflow step
7. For each step:
   - `ToolGateway.execute(step.tool_name, step.arguments, chat_request)` is called
   - result is appended to a `steps` list
8. After all steps finish:
   - service returns `WorkflowResult(completed=True, steps=...)`
9. Endpoint returns that workflow result.

Response:

- Whether workflow completed
- Per-step tool results

## 2.12 `POST /v1/admin/router/retrain`

What happens:

1. Request reaches `retrain_router()`.
2. Auth is required.
3. Endpoint calls `service.admin.retrain_router()`.
4. `AdminService.retrain_router()` calls `router_trainer.train()`.
5. The trainer rebuilds the learned routing model from training data.
6. Returned summary includes:
   - number of records used
   - output model path
   - evaluation accuracy
7. Endpoint returns that summary JSON.

Response:

- Router retraining summary.

## 2.13 `POST /v1/admin/router/rollback`

What happens:

1. Request reaches `rollback_router()`.
2. Auth is required.
3. Endpoint calls `service.admin.rollback_router()`.
4. `AdminService.rollback_router()` calls `router_registry.rollback()`.
5. If a previous router model exists:
   - registry returns its record
6. If not:
   - service returns `{"status": "no_previous_model"}`

Response:

- Rolled-back model metadata, or a no-op status.

## 2.14 `POST /v1/admin/experiments/update`

What happens:

1. Request reaches `update_experiment()`.
2. FastAPI validates JSON into `ExperimentUpdateRequest`.
3. Auth is required.
4. Endpoint calls `service.admin.update_experiment(request)`.
5. The admin service:
   - loads current experiment registry
   - finds or creates the route entry
   - rewrites the route’s variant list from `variant_weights`
6. The new registry is written back to the YAML file on disk.
7. In-memory registry cache is also updated.
8. The updated route config is returned.

Response:

- New experiment configuration for that route.

## 2.15 `POST /v1/admin/cache/invalidate`

What happens:

1. Request reaches `invalidate_cache()`.
2. FastAPI validates JSON into `CacheInvalidateRequest`.
3. Auth is required.
4. Endpoint calls `service.admin.invalidate_cache(request)`.
5. Admin service scans Redis keys matching the semantic cache namespace for that tenant.
6. Optional filters may further narrow deletion by:
   - `user_id`
   - `route`
7. Matching keys are deleted from Redis.
8. Endpoint returns `{"status": "invalidated"}`.

Response:

- Confirms cache invalidation completed.

---

## 3. Enterprise RAG Endpoints

Source: `project2-rag/app/main.py`

## 3.1 `GET /healthz`

What happens:

1. Request reaches `healthz()` in the RAG app.
2. This path is excluded from auth and rate limiting.
3. Endpoint calls `service.health()`.
4. `RagFoundationService.health()`:
   - pings PostgreSQL
   - pings Redis
   - updates health metrics
   - builds component status entries
5. If all components are OK, overall status is `ok`.
6. Otherwise status is `degraded`.
7. The health response is returned.

Response:

- Service status
- Environment
- Per-component status for PostgreSQL and Redis

## 3.2 `GET /readyz`

What happens:

1. Request reaches `readyz()`.
2. Like `/healthz`, it skips auth and rate limiting.
3. It calls the same `service.health()` method.
4. Same DB and Redis checks happen.
5. The same health-style response is returned.

Response:

- Readiness/health style JSON.

## 3.3 `GET /metrics`

What happens:

1. Request reaches `metrics()`.
2. No auth or rate limiting is applied for this path.
3. Handler calls `metrics_response()`.
4. Prometheus-style metrics are returned.

Response:

- Metrics payload for monitoring.

## 3.4 `GET /v1/foundation/info`

What happens:

1. Request reaches `foundation_info()`.
2. Middleware authenticates and rate-limits the caller.
3. Endpoint gets `RagFoundationService`.
4. It calls `service.foundation_info()`.
5. That method returns a static structured description of the RAG platform:
   - project name
   - current stage
   - long capability description
   - next goals

Response:

- Informational metadata about the RAG service.

## 3.5 `POST /v1/ingestion/sources`

What happens:

1. Request reaches `register_source()`.
2. FastAPI validates JSON into `SourceRegistrationRequest`.
3. Middleware authenticates and rate-limits the caller.
4. `require_admin` checks admin role.
5. Endpoint calls `service.ingestion.register_source(request)`.
6. Ingestion service:
   - upserts the source in PostgreSQL
   - creates an ingestion job row with status `registered`
   - records source type in job metadata
   - increments ingestion metrics
7. It returns:
   - job ID
   - source ID
   - registered status
   - success detail

Response:

- Confirmation that the source is registered for later indexing.

## 3.6 `POST /v1/ingestion/files`

What happens:

1. Request reaches `ingest_file()`.
2. FastAPI reads multipart form data:
   - tenant ID
   - optional source URI
   - owner dept
   - access level
   - tags
   - metadata JSON
   - uploaded file
3. Middleware authenticates and rate-limits the caller.
4. `require_admin` checks admin role.
5. The endpoint:
   - splits comma-separated tags
   - parses `metadata_json`
6. If `metadata_json` is invalid:
   - endpoint returns HTTP 400
7. It builds `FileIngestMetadata`.
8. Endpoint calls `service.ingestion.ingest_file(file=file, metadata=request)`.
9. Ingestion service reads file bytes.
10. If file is too large:
   - raises `ValueError`
   - endpoint converts it to HTTP 400
11. File SHA-256 is computed.
12. PostgreSQL is checked for an existing document with same tenant, source URI, and hash.
13. A job row is created in PostgreSQL with status `queued`.
14. If the same document already exists:
   - job is updated to `unchanged`
   - parsing and reindexing are skipped
   - job + existing document info are returned
15. If it is new or changed:
   - job moves to `parsing`
   - parser service tries to extract text
16. Parsing path:
   - Azure Document Intelligence for PDF/Office-like files when enabled
   - otherwise Unstructured API when enabled
   - otherwise local text fallback parser
17. Extracted metadata is merged with user metadata and parser metadata.
18. `_store_parsed_document(...)` then runs:
   - inserts document row into PostgreSQL
   - chunks text into parent and child chunks
   - inserts chunk rows into PostgreSQL
   - creates embeddings for all chunks
   - stores chunk embeddings in PostgreSQL/pgvector tables
   - updates chunk metrics
19. Job is updated to `completed` with parser, chunking, and embedding details.
20. If any failure happens:
   - job is updated to `failed`
   - failure metrics are incremented
   - exception is re-raised
21. Final job row is fetched from PostgreSQL.
22. Endpoint returns:
   - job status
   - document metadata
   - chunking summary
   - embedding summary

Response:

- Full ingest result for the uploaded file.

## 3.7 `GET /v1/ingestion/jobs/{job_id}`

What happens:

1. Request reaches `get_ingestion_job(job_id)`.
2. FastAPI parses `job_id` as UUID.
3. Middleware authenticates and rate-limits the caller.
4. Endpoint calls `service.ingestion.get_job(job_id)`.
5. Ingestion service fetches job row from PostgreSQL.
6. If no job exists:
   - endpoint raises HTTP 404
7. If job exists:
   - it is returned directly

Response:

- Current state of a specific ingestion job.

## 3.8 `POST /v1/index/sources/sync`

What happens:

1. Request reaches `sync_source()`.
2. FastAPI validates JSON into `SourceSyncRequest`.
3. Middleware authenticates and rate-limits the caller.
4. `require_admin` checks admin role.
5. Endpoint calls `service.freshness.sync_source(request)`.
6. Freshness service loads the source record from PostgreSQL.
7. If source is missing:
   - raises `ValueError`
   - endpoint converts it to HTTP 404 or 400 depending on message
8. If request says `deleted=true`:
   - a reindex run row is created with mode `delete_cleanup`
   - all documents for that source are deleted from PostgreSQL
   - source state is marked deleted
   - retrieval and rerank caches in Redis are invalidated
   - reindex run is marked completed
   - response is fetched and returned
9. If not deleting and `content` is missing:
   - raises `ValueError`
   - endpoint turns it into HTTP 400
10. If content is provided:
   - a reindex run row is created with mode `incremental`
   - `ingest_source_content(...)` is called
11. `ingest_source_content(...)`:
   - hashes the incoming source content
   - checks if same hash is already indexed
   - creates a job row
12. If unchanged:
   - job becomes `unchanged`
   - no reindexing is done
   - returns unchanged response
13. If changed:
   - job becomes `parsing`
   - old documents for the source are deleted
   - document is inserted
   - text is chunked
   - embeddings are created
   - chunks and embeddings are inserted
   - job becomes `completed`
14. Back in freshness service:
   - source state becomes `indexed`
   - `last_seen_sha256` is updated
   - next recheck time is scheduled
   - caches are invalidated if content changed
   - reindex run is marked completed
15. On failure:
   - source state becomes `failed`
   - reindex run becomes `failed`
16. Final reindex run row is fetched and returned.

Response:

- Reindex run result for delete cleanup or incremental source refresh.

## 3.9 `POST /v1/index/reindex`

What happens:

1. Request reaches `queue_reindex()`.
2. FastAPI validates JSON into `ReindexRequest`.
3. Middleware authenticates and rate-limits the caller.
4. `require_admin` checks admin role.
5. Endpoint calls `service.freshness.queue_reindex(request)`.
6. If `full_reindex=true`:
   - a reindex run row is created with mode `full`
   - all active sources for the tenant are loaded from PostgreSQL
   - each source is marked `stale`
   - retrieval and rerank caches are invalidated
   - reindex run is marked completed
   - final run row is returned
7. If `full_reindex=false` and `source_id` is missing:
   - raises `ValueError`
   - endpoint converts it to HTTP 400
8. If source-specific incremental reindex is requested:
   - source existence is checked
   - a reindex run row is created
   - that source is marked `stale`
   - caches are invalidated
   - run is marked completed
9. On failure:
   - run becomes `failed`
10. Final run row is fetched and returned.

Response:

- Reindex queueing result, not the full indexing output itself.

## 3.10 `POST /v1/retrieval/search`

What happens:

1. Request reaches `retrieval_search()`.
2. FastAPI validates JSON into `RetrievalRequest`.
3. Middleware authenticates and rate-limits the caller.
4. Endpoint calls `service.retrieval.search(request)`.
5. Retrieval service starts tracing and timing.
6. It validates access scope:
   - if caller asks for `owner_dept` outside their own departments, it raises `ValueError`
   - endpoint converts that into HTTP 403
7. Retrieval cache key is built from:
   - tenant
   - clearance
   - departments
   - query
   - retrieval mode
   - top-k settings
   - advanced retrieval flags
   - filters
   - embedding version
   - rerank model
8. If retrieval caching is enabled:
   - Redis is checked first
9. If cache hit:
   - cached response is returned with `cache_hit=true`
   - metrics are updated
10. If cache miss:
   - top-k values are finalized
11. Candidate retrieval begins:
   - baseline path if no advanced features requested
   - advanced path if `use_multi_query` or `use_hyde` is true
12. Baseline retrieval:
   - `dense` mode embeds query and runs pgvector search in PostgreSQL
   - `keyword` mode runs keyword search in PostgreSQL
   - `hybrid` mode runs both and combines them with reciprocal rank fusion
13. Advanced retrieval may add:
   - multi-query variants from query expansion service
   - HyDE synthetic query text
   - more dense/keyword searches for those variants
   - deduplication of hits
14. Candidate hits are sent to reranker service.
15. Reranker returns the best `top_n` hits and rerank summary.
16. Final `RetrievalResponse` is built.
17. If caching is enabled:
   - the response is written to Redis with TTL
18. Trace and metrics are updated.
19. Response is returned.

Response:

- Final ranked hits
- Retrieval mode
- Rerank summary
- Advanced retrieval summary
- Cache hit status

## 3.11 `GET /v1/retrieval/evaluate`

What happens:

1. Request reaches `retrieval_evaluate()`.
2. Middleware authenticates and rate-limits the caller.
3. `require_admin` checks admin role.
4. Endpoint calls `service.retrieval_eval.compare_baseline_vs_advanced()`.
5. Evaluation service loads retrieval eval cases from JSON dataset on disk.
6. For each case:
   - runs baseline retrieval with no advanced features
   - runs advanced retrieval with multi-query and HyDE enabled
7. It checks whether expected chunk IDs appear in each result set.
8. It accumulates:
   - baseline hit rate
   - advanced hit rate
   - baseline average hit count
   - advanced average hit count
9. Final evaluation summary is returned.

Response:

- Retrieval quality comparison between baseline and advanced retrieval.

## 3.12 `GET /v1/evals/rag`

What happens:

1. Request reaches `rag_evaluate()`.
2. Middleware authenticates and rate-limits the caller.
3. `require_admin` checks admin role.
4. Endpoint calls `service.retrieval_eval.evaluate_rag()`.
5. Evaluation service loads RAG eval cases from JSON dataset on disk.
6. For each case:
   - retrieval is run
   - answer generation is run
   - answer and context are scored
7. Scoring includes:
   - faithfulness
   - answer relevance
   - context precision at k
8. Each case is marked pass/fail with reasons.
9. Aggregate scores are calculated across all cases.
10. Scores are compared against configured thresholds.
11. Prometheus metrics for evaluation are updated.
12. Final `RagEvalSummary` is returned.

Response:

- Overall RAG evaluation result
- Aggregate metrics
- Thresholds
- Pass/fail status
- Per-case results

## 3.13 `POST /v1/context/assemble`

What happens:

1. Request reaches `context_assemble()`.
2. FastAPI validates JSON into `ContextAssemblyRequest`.
3. Middleware authenticates and rate-limits the caller.
4. Endpoint calls `service.context_builder.assemble(request)`.
5. Context builder starts tracing and timing.
6. It creates an internal retrieval request using:
   - tenant
   - user clearance
   - user departments
   - query
   - nested retrieval settings
7. It calls retrieval service to get candidate hits.
8. If parent-context boosting is enabled:
   - for child chunks, parent chunk IDs are collected
   - parent chunks are fetched from PostgreSQL
   - missing parents are appended to the hit list
9. Conversation history is packed into a token budget.
10. Retrieved chunks are packed into a context budget.
11. Large chunks may be compressed before packing.
12. Citation objects are built for every included chunk.
13. Final response includes:
   - packed context text
   - packed history text
   - citations
   - token usage estimates
   - compression count
14. Metrics and trace annotations are recorded.

Response:

- Ready-to-use packed retrieval context for answer generation.

## 3.14 `POST /v1/answer/generate`

What happens:

1. Request reaches `answer_generate()`.
2. FastAPI validates JSON into `AnswerGenerationRequest`.
3. Middleware authenticates and rate-limits the caller.
4. Endpoint calls `service.generation.answer(request)`.
5. Generation service starts tracing and timing.
6. It first calls context builder:
   - this internally runs retrieval
   - packs history
   - packs context
   - builds citations
7. If there are no citations or no usable packed context:
   - service returns the configured "not found" answer
   - marks response as `grounded=false`
8. If context exists:
   - generation continues
9. `_generate_answer_text(...)` is called.
10. If Azure OpenAI client is configured:
   - system prompt tells model to answer only from provided context
   - packed history is added as system context if present
   - packed retrieval context is added as system context
   - user query is added
   - model is called through circuit breaker and retry wrapper
11. If model call fails, or client is not configured:
   - heuristic fallback answer is produced from first useful context content
12. The answer is compared against the configured not-found message to decide whether it is grounded.
13. Metrics are updated:
   - request outcome
   - latency
   - estimated generation cost
14. Response object is built with:
   - answer
   - citations
   - grounded flag
   - model name
   - full context assembly output
15. Trace annotations are recorded.
16. Endpoint returns the answer response.
17. If retrieval access validation fails or another `ValueError` happens underneath:
   - endpoint turns it into HTTP 403

Response:

- Final grounded answer plus citations and packed context details.

---

## 4. Startup and Where the Services Come From

This matters because every endpoint depends on shared service objects.

### 4.1 Copilot startup

When the Copilot app starts:

1. `lifespan()` in `app/service.py` runs.
2. Settings are loaded.
3. Logging is configured.
4. Secrets are initialized and runtime secrets are applied.
5. Redis client is created.
6. `CopilotService` is created and stored on `app.state.service`.
7. Warmup may call embedding once.

So every Copilot endpoint that needs business logic uses the same `CopilotService` instance.

### 4.2 RAG startup

When the RAG app starts:

1. `lifespan()` in `project2-rag/app/service.py` runs.
2. `RagFoundationService` is created.
3. During `startup()`:
   - logging is configured
   - secrets are resolved
   - PostgreSQL connects
   - schema is initialized
   - Redis connects
   - optional background index worker starts
4. The service is stored on `app.state.service`.

So every RAG endpoint shares the same PostgreSQL, Redis, retrieval, ingestion, and generation service graph.

---

## 5. Short Summary

### Copilot app is mainly about:

- chat
- streaming chat
- experiments
- prompt routing
- semantic cache
- Redis-backed retrieval
- admin controls

### RAG app is mainly about:

- source registration
- file ingestion
- parsing
- chunking
- embeddings
- PostgreSQL/pgvector retrieval
- context assembly
- grounded answer generation
- reindexing and freshness
- retrieval and RAG evaluation

