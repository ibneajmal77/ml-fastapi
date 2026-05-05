from __future__ import annotations

import time
from collections.abc import Awaitable, Callable


class CircuitBreaker:
    def __init__(self, *, failure_threshold: int, reset_seconds: int) -> None:
        self._failure_threshold = failure_threshold
        self._reset_seconds = reset_seconds
        self._failures = 0
        self._opened_at: float | None = None

    async def call(self, func: Callable[[], Awaitable]):
        if self._opened_at is not None:
            elapsed = time.time() - self._opened_at
            if elapsed < self._reset_seconds:
                raise RuntimeError("Circuit breaker is open")
            self._opened_at = None
            self._failures = 0

        try:
            result = await func()
        except Exception:
            self._failures += 1
            if self._failures >= self._failure_threshold:
                self._opened_at = time.time()
            raise
        self._failures = 0
        return result
