import pytest

from app.circuit_breaker import CircuitBreaker


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_failure_threshold():
    breaker = CircuitBreaker(failure_threshold=2, reset_seconds=60)

    async def fail():
        raise RuntimeError("provider down")

    async def succeed():
        return "ok"

    with pytest.raises(RuntimeError, match="provider down"):
        await breaker.call(fail)
    with pytest.raises(RuntimeError, match="provider down"):
        await breaker.call(fail)
    with pytest.raises(RuntimeError, match="Circuit breaker is open"):
        await breaker.call(succeed)


@pytest.mark.asyncio
async def test_circuit_breaker_stream_failures_open_breaker():
    breaker = CircuitBreaker(failure_threshold=1, reset_seconds=60)

    async def stream_factory():
        async def items():
            raise RuntimeError("stream failed")
            yield "never"

        return items()

    async def succeed():
        return "ok"

    with pytest.raises(RuntimeError, match="stream failed"):
        _ = [item async for item in breaker.stream(stream_factory)]
    with pytest.raises(RuntimeError, match="Circuit breaker is open"):
        await breaker.call(succeed)
