from __future__ import annotations

import hashlib
import json

from redis.asyncio import Redis

from app.config import Settings


class RedisClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: Redis | None = None

    async def connect(self) -> None:
        self._client = Redis.from_url(self._settings.redis_url, decode_responses=True)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def ping(self) -> bool:
        if self._client is None:
            return False
        result = await self._client.ping()
        return bool(result)

    async def get_json(self, key: str) -> dict | list | None:
        if self._client is None:
            return None
        payload = await self._client.get(key)
        if not payload:
            return None
        return json.loads(payload)

    async def set_json(self, key: str, value: dict | list, *, ttl_seconds: int) -> None:
        if self._client is None:
            return
        await self._client.set(key, json.dumps(value), ex=ttl_seconds)

    async def delete_by_prefix(self, prefix: str) -> int:
        if self._client is None:
            return 0
        deleted = 0
        async for key in self._client.scan_iter(match=f"{prefix}*"):
            deleted += await self._client.delete(key)
        return deleted

    def make_key(self, cache_name: str, payload: dict) -> str:
        normalized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return f"{self._settings.cache_namespace}:{cache_name}:{digest}"

    @property
    def namespace_prefix(self) -> str:
        return self._settings.cache_namespace

    @property
    def client(self) -> Redis | None:
        return self._client
