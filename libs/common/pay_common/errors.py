"""Standard error envelope shared by every service.

All non-2xx responses use the same JSON shape defined in the API specs::

    {
      "errors": [
        {
          "code": "400.PAY.1000",
          "message": "Badly formed request",
          "details": [{"attributeName": "amount", "reason": "..."}]
        }
      ]
    }

``code`` follows the pattern ``{status}.{domain}.{sequence}``. ``details`` is
present (and may be populated) only for validation-type errors (400/409/422)
and is an empty array otherwise.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Iterable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("pay_common.errors")


class ErrorDetail(BaseModel):
    attributeName: str
    reason: str


class ErrorItem(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorEnvelope(BaseModel):
    errors: list[ErrorItem]


class APIError(Exception):
    """Raised anywhere in a service to produce the standard error envelope.

    Parameters
    ----------
    status_code:
        HTTP status returned to the client.
    code:
        Full ``{status}.{domain}.{sequence}`` error code.
    message:
        Human-readable summary.
    details:
        Optional list of ``(attributeName, reason)`` pairs. Only meaningful for
        400/409/422 responses; ignored (rendered as ``[]``) otherwise.
    headers:
        Optional extra response headers (e.g. ``Retry-After``).
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Iterable[tuple[str, str]] | Iterable[ErrorDetail] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers or {}
        self.details: list[ErrorDetail] = []
        # Validation-type errors carry details; the spec's concrete 404 examples
        # also include a details entry (e.g. the missing id), so 404 is included.
        if details and status_code in (400, 404, 409, 422):
            for d in details:
                if isinstance(d, ErrorDetail):
                    self.details.append(d)
                else:
                    self.details.append(ErrorDetail(attributeName=d[0], reason=d[1]))

    def to_response(self) -> JSONResponse:
        envelope = ErrorEnvelope(
            errors=[ErrorItem(code=self.code, message=self.message, details=self.details)]
        )
        return JSONResponse(
            status_code=self.status_code,
            content=envelope.model_dump(),
            headers=self.headers,
        )


# --- Convenience constructors for the codes used across the specs ---------- #


def bad_request(message: str = "Badly formed request", details=None, domain: str = "PAY") -> APIError:
    return APIError(400, f"400.{domain}.1000", message, details)


def unauthorized_expired() -> APIError:
    # Gateway-origin error; kept here so services can raise it uniformly.
    return APIError(401, "401.GATEWAY.1001", "Access token has expired")


def invalid_signature() -> APIError:
    return APIError(401, "401.PAY.1003", "Invalid Stripe-Signature")


def payment_required() -> APIError:
    return APIError(402, "402.PAY.1000", "Card declined by the issuer or processor")


def forbidden(domain: str = "PAY") -> APIError:
    return APIError(403, f"403.{domain}.1000", "Caller is not authorized to access this resource")


def not_found(attribute: str, reason: str, domain: str = "PAY") -> APIError:
    return APIError(
        404,
        f"404.{domain}.1000",
        "The requested resource was not found",
        [(attribute, reason)],
    )


def not_acceptable(domain: str = "PAY") -> APIError:
    return APIError(406, f"406.{domain}.1000", "Requested media type is not supported")


def conflict(attribute: str, reason: str, domain: str = "PAY") -> APIError:
    return APIError(
        409,
        f"409.{domain}.1000",
        "Request conflicts with the current resource state",
        [(attribute, reason)],
    )


def unprocessable(attribute: str, reason: str, message: str = "Badly formed request", domain: str = "PAY") -> APIError:
    return APIError(422, f"422.{domain}.1000", message, [(attribute, reason)])


def too_many_requests(retry_after: int = 1) -> APIError:
    return APIError(
        429,
        "429.GATEWAY.1000",
        "Rate limit exceeded",
        headers={"Retry-After": str(retry_after)},
    )


def internal_error(domain: str = "PAY") -> APIError:
    return APIError(500, f"500.{domain}.1000", "An unexpected error occurred")


def service_unavailable() -> APIError:
    return APIError(503, "503.GATEWAY.1000", "Upstream service temporarily unavailable")


# --- Exception handlers ---------------------------------------------------- #


def _envelope(status: int, code: str, message: str, details: list[dict[str, Any]] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"errors": [{"code": code, "message": message, "details": details or []}]},
    )


def _correlation_id(request: Request) -> str | None:
    return getattr(request.state, "correlation_id", None)


def install_error_handlers(app: FastAPI, domain: str = "PAY") -> None:
    """Register handlers that render every error as the standard envelope.

    Beyond the framework/domain errors, this covers the failure modes that
    matter in a microservice: database faults, upstream/dependency failures,
    and timeouts — each mapped to the correct code and logged with the request's
    Correlation-ID for traceability.
    """

    # Imported lazily so services that somehow lack SQLAlchemy still import
    # pay_common.errors (the handlers simply won't fire).
    try:
        from sqlalchemy.exc import IntegrityError, SQLAlchemyError
    except Exception:  # pragma: no cover
        IntegrityError = SQLAlchemyError = None  # type: ignore

    try:
        from .resilience import UpstreamError
    except Exception:  # pragma: no cover
        UpstreamError = None  # type: ignore

    @app.exception_handler(APIError)
    async def _handle_api_error(request: Request, exc: APIError) -> JSONResponse:  # noqa: D401
        # 5xx are real faults worth an error log; 4xx are client-driven (info).
        level = logging.ERROR if exc.status_code >= 500 else logging.INFO
        log.log(
            level,
            "APIError %s %s -> %s (cid=%s)",
            request.method,
            request.url.path,
            exc.code,
            _correlation_id(request),
        )
        return exc.to_response()

    if IntegrityError is not None:

        @app.exception_handler(IntegrityError)
        async def _handle_integrity(request: Request, exc: Exception) -> JSONResponse:
            log.warning(
                "DB integrity error on %s %s (cid=%s): %s",
                request.method, request.url.path, _correlation_id(request), exc,
            )
            return _envelope(
                409,
                f"409.{domain}.1000",
                "Request conflicts with the current resource state",
            )

        @app.exception_handler(SQLAlchemyError)
        async def _handle_db(request: Request, exc: Exception) -> JSONResponse:
            # Connection loss, operational errors, etc. — the datastore
            # dependency is unavailable; surface as an upstream 503.
            log.error(
                "DB error on %s %s (cid=%s): %s",
                request.method, request.url.path, _correlation_id(request), exc,
            )
            return _envelope(503, "503.GATEWAY.1000", "Upstream service temporarily unavailable")

    if UpstreamError is not None:

        @app.exception_handler(UpstreamError)
        async def _handle_upstream(request: Request, exc: Exception) -> JSONResponse:
            log.error(
                "Upstream failure on %s %s (cid=%s): %s",
                request.method, request.url.path, _correlation_id(request), exc,
            )
            return _envelope(503, "503.GATEWAY.1000", "Upstream service temporarily unavailable")

    @app.exception_handler(asyncio.TimeoutError)
    async def _handle_timeout(request: Request, exc: Exception) -> JSONResponse:
        log.error(
            "Timeout on %s %s (cid=%s)",
            request.method, request.url.path, _correlation_id(request),
        )
        return _envelope(503, "503.GATEWAY.1000", "Upstream service temporarily unavailable")

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = []
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
            details.append({"attributeName": ".".join(loc) or "request", "reason": err.get("msg", "invalid")})
        return _envelope(400, f"400.{domain}.1000", "Badly formed request", details)

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        status = exc.status_code
        mapping = {
            401: (f"401.{domain}.1000", "Authentication is required"),
            403: (f"403.{domain}.1000", "Caller is not authorized to access this resource"),
            404: (f"404.{domain}.1000", "The requested resource was not found"),
            405: (f"405.{domain}.1000", "Method not allowed"),
            406: (f"406.{domain}.1000", "Requested media type is not supported"),
        }
        code, message = mapping.get(status, (f"{status}.{domain}.1000", str(exc.detail)))
        return _envelope(status, code, message)

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Last-resort catch-all: never leak internals to the client.
        log.exception(
            "Unhandled %s on %s %s (cid=%s)",
            type(exc).__name__, request.method, request.url.path, _correlation_id(request),
        )
        return _envelope(500, f"500.{domain}.1000", "An unexpected error occurred")
