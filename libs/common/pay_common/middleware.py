"""Cross-cutting HTTP middleware shared by all services.

* Correlation-ID: echo the client's ``Correlation-ID`` header on the response,
  or generate one if omitted (the specs say the gateway generates it when
  absent). Also stashed on ``request.state`` for logging/business use.
* Accept negotiation: the only media type these APIs produce is
  ``application/json``. Any other explicit ``Accept`` value yields ``406``.
"""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from .ids import correlation_id as _new_correlation_id

CORRELATION_HEADER = "Correlation-ID"


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or _new_correlation_id()
        request.state.correlation_id = cid
        response: Response = await call_next(request)
        response.headers[CORRELATION_HEADER] = cid
        return response


class AcceptJsonMiddleware(BaseHTTPMiddleware):
    """Return 406 when the client explicitly requests a non-JSON media type."""

    def __init__(self, app, domain: str = "PAY"):
        super().__init__(app)
        self.domain = domain

    async def dispatch(self, request: Request, call_next):
        accept = request.headers.get("Accept")
        if accept:
            acceptable = [a.split(";")[0].strip().lower() for a in accept.split(",")]
            ok = any(a in ("application/json", "*/*", "application/*") for a in acceptable)
            if not ok:
                cid = request.headers.get(CORRELATION_HEADER) or _new_correlation_id()
                from starlette.responses import JSONResponse

                return JSONResponse(
                    status_code=406,
                    content={
                        "errors": [
                            {
                                "code": f"406.{self.domain}.1000",
                                "message": "Requested media type is not supported",
                                "details": [],
                            }
                        ]
                    },
                    headers={CORRELATION_HEADER: cid},
                )
        return await call_next(request)
