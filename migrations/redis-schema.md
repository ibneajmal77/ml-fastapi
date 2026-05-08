# Redis Schema

Current namespace version: `v1`, defined by `REDIS_NAMESPACE_VERSION` in `app/versioning.py`.
Versioned keys are built with `namespaced_key(...)` and use colon-delimited parts.

## Versioned Keys

| Key pattern | Type | TTL | Owner | Payload |
| --- | --- | --- | --- | --- |
| `v1:memory:{user_id}:{session_id}` | list | `MEMORY_TTL_SECONDS` | `ConversationMemory` | `ChatMessage` JSON. Trimmed to `MEMORY_MAX_TURNS * 2`; older turns may be replaced by a system summary. |
| `v1:ratelimit:min:{tenant_id}:{user_id}` | string counter | 60 seconds | `RateLimiter` | Requests in the current minute window. |
| `v1:ratelimit:burst:{tenant_id}:{user_id}` | string counter | 10 seconds | `RateLimiter` | Requests in the current burst window. |
| `v1:ratelimit:block:{tenant_id}:{user_id}` | string | `ABUSE_BLOCK_SECONDS` | `RateLimiter` | Presence blocks abusive clients. |
| `v1:scache:{tenant_id}:{user_id}:{route}:{model}:{prompt_version}:{prompt_variant}:{corpus_version}` | hash | `SEMANTIC_CACHE_TTL_SECONDS` | `SemanticCache` | Field is a query hash. Value contains `normalized_query`, serialized `CacheEntry`, and optional embedding. |
| `v1:retrieval:{corpus_version}:{tenant_id}` | set | none | `RetrievalIndex` | Chunk IDs available to retrieval for a tenant and corpus version. |
| `v1:retrievalchunk:{corpus_version}:{tenant_id}:{chunk_id}` | string | none | `RetrievalIndex` | JSON object with serialized `DocumentChunk` and embedding. |
| `v1:retrievalbucket:{corpus_version}:{tenant_id}:{bucket}` | set | none | `RetrievalIndex` | Chunk IDs grouped by embedding sign bucket for candidate narrowing. |
| `v1:connectorquota:{tenant_id}:{user_id}:{connector}` | string counter | 60 seconds | `ConnectorManager` | Per-connector request count. |
| `v1:connectors:audit` | list | none | `ConnectorManager` | `ConnectorAuditEvent` JSON rows. |

## Unversioned Operational Keys

These keys currently do not use `REDIS_NAMESPACE_VERSION`. Treat shape changes as migration events
and document them here before rollout.

| Key pattern | Type | TTL | Owner | Payload |
| --- | --- | --- | --- | --- |
| `router:decisions` | list | none | `EventRecorder` | JSON route decision events for analytics. |
| `cache:events` | list | none | `CopilotService` | JSON cache hit and miss events for analytics. |
| `experiments:assignments` | list | none | `ExperimentRegistry` | `ExperimentAssignment` JSON rows. |
| `experiments:outcomes` | list | none | `ExperimentRegistry` | `ExperimentOutcome` JSON rows. |
| `cost:totals:user` | hash | none | `CostTracker` | Hash field is user ID; value is cumulative estimated USD. |
| `cost:totals:route` | hash | none | `CostTracker` | Hash field is route; value is cumulative estimated USD. |
| `cost:totals:model` | hash | none | `CostTracker` | Hash field is model deployment; value is cumulative estimated USD. |

## Migration Rules

1. Bump `REDIS_NAMESPACE_VERSION` when a versioned key shape or payload contract changes.
2. Keep dual-read compatibility where feasible during rolling deployments.
3. Invalidate semantic cache keys through the admin cache invalidation path after prompt, model, or corpus changes.
4. Coordinate retrieval invalidation with corpus version changes so stale chunk and bucket keys are not reused.
5. For unversioned operational keys, add a migration note here and update analytics readers in the same change.
