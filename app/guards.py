from dataclasses import dataclass

import tiktoken
from fastapi import HTTPException, status
from redis.asyncio import Redis

from app.config import Settings
from app.versioning import namespaced_key


@dataclass(slots=True)
class RequestBudget:
    input_chars: int
    input_tokens: int
    truncated: bool = False
    message: str = ""


class BudgetGuard:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def validate_message(self, message: str) -> RequestBudget:
        input_chars = len(message)
        input_tokens = len(self.encoding.encode(message))
        if input_chars > self.settings.max_input_chars:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Input exceeds max_input_chars={self.settings.max_input_chars}",
            )
        if input_tokens > self.settings.max_input_tokens:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Input exceeds max_input_tokens={self.settings.max_input_tokens}",
            )
        return RequestBudget(input_chars=input_chars, input_tokens=input_tokens, message=message)


class RateLimiter:
    def __init__(self, redis_client: Redis, settings: Settings) -> None:
        self.redis = redis_client
        self.settings = settings

    async def check(self, tenant_id: str, user_id: str) -> None:
        blocked_key = namespaced_key("ratelimit", "block", tenant_id, user_id)
        if await self.redis.exists(blocked_key):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Client temporarily blocked for abusive traffic",
            )
        minute_key = namespaced_key("ratelimit", "min", tenant_id, user_id)
        burst_key = namespaced_key("ratelimit", "burst", tenant_id, user_id)
        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.incr(minute_key)
            await pipe.expire(minute_key, 60)
            await pipe.incr(burst_key)
            await pipe.expire(burst_key, 10)
            minute_count, _, burst_count, _ = await pipe.execute()
        minute_count = int(minute_count)
        burst_count = int(burst_count)
        if burst_count > self.settings.abuse_burst_threshold:
            await self.redis.setex(blocked_key, self.settings.abuse_block_seconds, "1")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Client blocked for abusive burst traffic",
            )
        if burst_count > self.settings.requests_per_10_seconds:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded: {self.settings.requests_per_10_seconds} requests/10 seconds",
            )
        if minute_count > self.settings.requests_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded: {self.settings.requests_per_minute} requests/minute",
            )
