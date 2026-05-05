from __future__ import annotations

from fastapi import HTTPException

from app.cache import RedisClient
from app.config import Settings


class RateLimitGuard:
    def __init__(self, cache: RedisClient, settings: Settings) -> None:
        self._cache = cache
        self._settings = settings

    async def enforce(self, *, tenant_id: str, user_id: str, path: str) -> None:
        scope = f"{tenant_id}:{user_id}:{path}"
        blocked_key = self._cache.make_key("abuse-block", {"scope": scope})
        client = self._cache.client
        if client is None:
            return
        if await client.get(blocked_key):
            raise HTTPException(status_code=429, detail="User is temporarily rate-limited")

        minute_key = self._cache.make_key("rate-minute", {"scope": scope})
        burst_key = self._cache.make_key("rate-burst", {"scope": scope})
        minute_count = await client.incr(minute_key)
        if minute_count == 1:
            await client.expire(minute_key, 60)
        burst_count = await client.incr(burst_key)
        if burst_count == 1:
            await client.expire(burst_key, 10)

        if (
            minute_count > self._settings.rate_limit_requests_per_minute
            or burst_count > self._settings.rate_limit_burst_per_10_seconds
        ):
            await client.set(blocked_key, "1", ex=self._settings.abuse_block_seconds)
            raise HTTPException(status_code=429, detail="Rate limit exceeded")
