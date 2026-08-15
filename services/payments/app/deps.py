from __future__ import annotations

from fastapi import Header

from pay_common.errors import bad_request

from .config import settings
from .services.stripe_gateway import StripeGateway

_gateway = StripeGateway(webhook_secret=settings.stripe_webhook_secret)


def get_gateway() -> StripeGateway:
    return _gateway


def require_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str:
    if not idempotency_key:
        raise bad_request(details=[("Idempotency-Key", "This header is required")])
    return idempotency_key
