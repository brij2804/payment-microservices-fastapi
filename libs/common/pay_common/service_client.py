"""Resilient async HTTP client for service-to-service calls.

When one microservice calls another, two failure modes must be handled
distinctly:

* **Transport / server failures** (connection refused, timeout, downstream 5xx)
  are transient — they are retried and guarded by a circuit breaker via
  :func:`call_with_resilience`, and surface to the caller as
  ``503.GATEWAY.1000`` once exhausted.
* **Downstream client errors** (4xx with the standard error envelope) are
  definitive — they are parsed and re-raised as the *same* :class:`APIError`
  (code/status/details preserved) so the error propagates faithfully across the
  call chain instead of being masked as a generic 500.

The ``Correlation-ID`` is propagated on every outbound request for end-to-end
tracing.
"""
from __future__ import annotations

import logging

import httpx

from .errors import APIError
from .resilience import CircuitBreaker, UpstreamUnavailable, call_with_resilience

log = logging.getLogger("pay_common.service_client")


class ServiceClient:
    def __init__(
        self,
        base_url: str,
        *,
        service_name: str = "downstream",
        timeout: float = 5.0,
        retries: int = 2,
        breaker: CircuitBreaker | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.service_name = service_name
        self._timeout = timeout
        self._retries = retries
        self._breaker = breaker or CircuitBreaker(service_name, failure_threshold=5, reset_timeout=30.0)
        self._client = client or httpx.AsyncClient(base_url=base_url, timeout=timeout)

    async def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json: dict | None = None,
        params: dict | None = None,
        correlation_id: str | None = None,
    ) -> httpx.Response:
        hdrs = dict(headers or {})
        if correlation_id:
            hdrs["Correlation-ID"] = correlation_id

        async def _do() -> httpx.Response:
            try:
                resp = await self._client.request(method, path, headers=hdrs, json=json, params=params)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.PoolTimeout, httpx.NetworkError) as exc:
                raise UpstreamUnavailable(f"{self.service_name}: {exc!r}") from exc
            if resp.status_code >= 500:
                # Transient downstream failure -> retryable / breaker-tripping.
                raise UpstreamUnavailable(f"{self.service_name} returned {resp.status_code}")
            return resp

        resp = await call_with_resilience(
            _do,
            breaker=self._breaker,
            retries=self._retries,
            timeout=self._timeout,
            label=f"{self.service_name} {method} {path}",
        )
        if resp.status_code >= 400:
            raise self._translate(resp)
        return resp

    async def get(self, path: str, **kwargs) -> httpx.Response:
        return await self.request("GET", path, **kwargs)

    async def post(self, path: str, **kwargs) -> httpx.Response:
        return await self.request("POST", path, **kwargs)

    def _translate(self, resp: httpx.Response) -> APIError:
        """Re-raise a downstream 4xx as the same APIError it represents."""
        try:
            err = resp.json()["errors"][0]
            details = [(d["attributeName"], d["reason"]) for d in err.get("details", [])]
            return APIError(resp.status_code, err["code"], err["message"], details or None)
        except Exception:
            return APIError(
                resp.status_code,
                f"{resp.status_code}.PAY.1000",
                "Downstream service returned an error",
            )

    async def aclose(self) -> None:
        await self._client.aclose()
