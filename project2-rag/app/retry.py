from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable


async def retry_async(
    fn: Callable[[], Awaitable],
    *,
    attempts: int,
    delay_seconds: float = 0.25,
    retry_on: tuple[type[BaseException], ...],
):
    last_error: BaseException | None = None
    for attempt in range(attempts):
        try:
            return await fn()
        except retry_on as exc:
            last_error = exc
            if attempt == attempts - 1:
                break
            await asyncio.sleep(delay_seconds * (attempt + 1))
    raise last_error if last_error is not None else RuntimeError("Retry failed without exception")
