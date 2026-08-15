"""Unit tests for the resilience primitives (no web layer)."""
from __future__ import annotations

import asyncio

import pytest

from pay_common.errors import APIError, bad_request
from pay_common.resilience import (
    CircuitBreaker,
    UpstreamUnavailable,
    call_with_resilience,
)


def run(coro):
    return asyncio.run(coro)


def test_circuit_breaker_opens_and_recovers():
    async def scenario():
        cb = CircuitBreaker("t", failure_threshold=2, reset_timeout=0.05)
        assert await cb.allow() is True
        await cb.record_failure()
        await cb.record_failure()
        assert cb.state == "open"
        assert await cb.allow() is False  # rejected while open
        await asyncio.sleep(0.06)
        assert await cb.allow() is True  # half-open probe allowed
        await cb.record_success()
        assert cb.state == "closed"

    run(scenario())


def test_retry_then_success():
    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise UpstreamUnavailable("boom")
        return "ok"

    result = run(call_with_resilience(flaky, retries=3, timeout=1.0, backoff=0.0))
    assert result == "ok"
    assert calls["n"] == 3


def test_exhausted_retries_raise_503():
    async def always_fail():
        raise UpstreamUnavailable("down")

    with pytest.raises(APIError) as ei:
        run(call_with_resilience(always_fail, retries=2, timeout=1.0, backoff=0.0))
    assert ei.value.status_code == 503
    assert ei.value.code == "503.GATEWAY.1000"


def test_timeout_maps_to_503():
    async def slow():
        await asyncio.sleep(1.0)

    with pytest.raises(APIError) as ei:
        run(call_with_resilience(slow, retries=0, timeout=0.02, backoff=0.0))
    assert ei.value.status_code == 503


def test_domain_error_not_retried():
    calls = {"n": 0}

    async def declines():
        calls["n"] += 1
        raise bad_request(details=[("amount", "bad")])

    with pytest.raises(APIError) as ei:
        run(call_with_resilience(declines, retries=3, timeout=1.0, backoff=0.0))
    assert ei.value.status_code == 400
    assert calls["n"] == 1  # not retried


def test_open_breaker_fails_fast():
    async def scenario():
        cb = CircuitBreaker("t", failure_threshold=1, reset_timeout=60)
        await cb.record_failure()  # opens
        called = {"n": 0}

        async def fn():
            called["n"] += 1
            return "x"

        with pytest.raises(APIError) as ei:
            await call_with_resilience(fn, breaker=cb, retries=2, timeout=1.0)
        assert ei.value.status_code == 503
        assert called["n"] == 0  # never invoked

    run(scenario())
