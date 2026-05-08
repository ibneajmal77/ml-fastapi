import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class CircuitBreaker:
    def __init__(self, *, failure_threshold: int, reset_seconds: int) -> None:
        self._failure_threshold = failure_threshold
        self._reset_seconds = reset_seconds
        self._failures = 0
        self._opened_at: float | None = None

    def _raise_if_open(self) -> None:
        if self._opened_at is None:
            return
        elapsed = time.time() - self._opened_at
        if elapsed < self._reset_seconds:
            raise RuntimeError("Circuit breaker is open")
        self._opened_at = None
        self._failures = 0

    def _record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._opened_at = time.time()

    def _record_success(self) -> None:
        self._failures = 0

    async def call(self, func: Callable[[], Awaitable[T]]) -> T:
        self._raise_if_open()
        try:
            result = await func()
        except Exception:
            self._record_failure()
            raise
        self._record_success()
        return result

    async def stream(self, func: Callable[[], Awaitable[AsyncIterator[T]]]) -> AsyncIterator[T]:
        self._raise_if_open()
        try:
            iterator = await func()
            async for item in iterator:
                yield item
        except Exception:
            self._record_failure()
            raise
        self._record_success()
