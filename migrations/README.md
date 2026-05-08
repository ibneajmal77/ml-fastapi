# Config And Redis Versioning

- `CONFIG_SCHEMA_VERSION` lives in [app/versioning.py](/D:/Projects/AI/Project1/app/versioning.py:1)
- `REDIS_NAMESPACE_VERSION` prefixes mutable Redis keys to support key-shape evolution.
- When changing config or Redis key structure:
  1. bump the relevant version constant,
  2. add a migration note here,
  3. keep dual-read compatibility where feasible,
  4. invalidate or migrate stale cache/memory namespaces deliberately.

## Current

- `CONFIG_SCHEMA_VERSION=1.0`
- `REDIS_NAMESPACE_VERSION=v1`
- Redis key patterns and TTLs are documented in [redis-schema.md](redis-schema.md).
