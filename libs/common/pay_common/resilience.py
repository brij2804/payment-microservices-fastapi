"""Resilience primitives for calls that cross a service boundary.

Anything that leaves the process — the payment provider, another microservice,
a downstream dependency — can be slow, flaky, or down. These helpers make those
calls fail *predictably* instead of hanging or cascading:

* :class:`CircuitBreaker` — trips open after repeated failures so a struggling
  dependency is given room to recover (and callers fail fast instead of piling
  on). Recovers via a half-open probe after ``reset_timeout``.
* :func:`call_with_resilience` — wraps a single async call with a timeout,
  bounded retries with exponential backoff (via **tenacity**), and an optional
  circuit breaker. Transient failures are retried; a domain :class:`APIError`
  is never retried. When retries/breaker are exhausted it raises
  ``503.GATEWAY.1000``.

Upstream failures are modelled with :class:`UpstreamError` (and subclasses)
so the calling layer can raise a transport-level error without importing HTTP
or DB specifics.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .errors import APIError, service_unavailable

log = logging.getLogger("pay_common.resilience")

T = TypeVar("T")


class UpstreamError(Exception):
    """A dependency across a service boundary failed in a transient way."""


class UpstreamTimeout(UpstreamError):
    """A dependency did not respond within the allotted time."""


class UpstreamUnavailable(UpstreamError):
    """A dependency was unreachable or returned a server-side error."""


class CircuitBreakerOpen(UpstreamError):
    """The circuit is open; the call was rejected without being attempted."""


# Exceptions considered transient and therefore retryable / breaker-tripping.
TRANSIENT_ERRORS: tuple[type[BaseException], ...] = (
    UpstreamError,
    asyncio.TimeoutError,
    TimeoutError,
    ConnectionError,
)


class CircuitBreaker:
    """A minimal async circuit breaker (closed → open → half-open → closed)."""

    def __init__(self, name: str, *, failure_threshold: int = 5, reset_timeout: float = 30.0) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self._failures = 0
        self._state = "closed"
        self._opened_at = 0.0
        self._lock = asyncio.Lock()

    @property
    def state(self) -> str:
        return self._state

    async def allow(self) -> bool:
        """Return True if a call may proceed; flips open→half-open when due."""
        async with self._lock:
            if self._state == "open":
                if (time.monotonic() - self._opened_at) >= self.reset_timeout:
                    self._state = "half_open"
                    log.info("circuit %s: open -> half_open (probing)", self.name)
                    return True
                return False
            return True

    async def record_success(self) -> None:
        async with self._lock:
            if self._state != "closed":
                log.info("circuit %s: %s -> closed", self.name, self._state)
            self._failures = 0
            self._state = "closed"

    async def record_failure(self) -> None:
        async with self._lock:
            self._failures += 1
            if self._state == "half_open" or self._failures >= self.failure_threshold:
                if self._state != "open":
                    log.warning("circuit %s: -> open after %d failure(s)", self.name, self._failures)
                self._state = "open"
                self._opened_at = time.monotonic()

    def reset(self) -> None:
        """Force the breaker back to a clean closed state (tests/ops)."""
        self._failures = 0
        self._state = "closed"
        self._opened_at = 0.0


def _is_transient(exc: BaseException, retry_on: tuple[type[BaseException], ...]) -> bool:
    """True when *exc* is a transient error that tenacity should retry."""
    return isinstance(exc, retry_on) and not isinstance(exc, APIError)


async def call_with_resilience(
    func: Callable[..., Awaitable[T]],
    *args: Any,
    breaker: CircuitBreaker | None = None,
    retries: int = 2,
    timeout: float = 5.0,
    backoff: float = 0.05,
    retry_on: tuple[type[BaseException], ...] = TRANSIENT_ERRORS,
    label: str | None = None,
    **kwargs: Any,
) -> T:
    """Invoke ``func`` with timeout + bounded retries (tenacity) + optional breaker.

    * **APIError** (domain errors, e.g. 402 decline) propagate immediately —
      never retried, never trip the breaker.
    * **Transient errors** (``UpstreamError``, ``asyncio.TimeoutError``,
      ``ConnectionError``) are retried up to *retries* times with exponential
      backoff starting at *backoff* seconds, then multiplied by 2 per attempt.
    * When the breaker is open the call is rejected immediately with 503.
    * When all tenacity attempts are exhausted, raises ``503.GATEWAY.1000``.
    """
    name = label or getattr(func, "__name__", "call")

    # Circuit-breaker gate — checked before tenacity even starts.
    if breaker is not None and not await breaker.allow():
        log.warning("circuit %s open: rejecting %s", breaker.name, name)
        raise service_unavailable()

    async def _attempt() -> T:
        """Single timed attempt; wraps timeout and breaker state recording."""
        try:
            result = await asyncio.wait_for(func(*args, **kwargs), timeout=timeout)
        except APIError:
            # Definitive domain answer — not a transport failure; do not retry.
            raise
        except asyncio.TimeoutError:
            if breaker is not None:
                await breaker.record_failure()
            raise UpstreamTimeout(f"{name} timed out after {timeout}s")
        except Exception as exc:
            if isinstance(exc, retry_on):
                if breaker is not None:
                    await breaker.record_failure()
            raise
        else:
            if breaker is not None:
                await breaker.record_success()
            return result

    # tenacity drives the retry loop with exponential backoff + jitter.
    retryer = AsyncRetrying(
        stop=stop_after_attempt(retries + 1),          # attempts = 1 initial + retries
        wait=wait_exponential(multiplier=backoff, min=backoff, max=30.0),
        retry=retry_if_exception_type(tuple(
            t for t in retry_on if not issubclass(t, APIError)
        )),
        reraise=False,                                  # we handle the final raise below
    )

    try:
        async for attempt in retryer:
            with attempt:
                attempt_num = retryer.statistics.get("attempt_number", 1)
                if attempt_num > 1:
                    log.warning("%s retry %d/%d", name, attempt_num - 1, retries)
                return await _attempt()
    except RetryError as exc:
        log.error("%s exhausted %d attempt(s): %s", name, retries + 1, exc.last_attempt.exception())
        raise service_unavailable()
    except APIError:
        raise
    except Exception as exc:
        # Should not normally be reached, but guard against unexpected paths.
        log.error("%s unexpected error: %s", name, exc)
        raise service_unavailable()

    # Unreachable — tenacity always raises RetryError or returns.
    raise service_unavailable()  # pragma: no cover
