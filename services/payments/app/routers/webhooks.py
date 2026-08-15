from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.errors import APIError, internal_error, invalid_signature

from ..database import get_db
from ..deps import get_gateway
from ..schemas import WebhookAck
from ..services.stripe_gateway import StripeGateway
from ..services.webhook_service import ingest_event

router = APIRouter(tags=["webhooks"])


@router.post("/webhooks/stripe", response_model=WebhookAck)
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: AsyncSession = Depends(get_db),
    gateway: StripeGateway = Depends(get_gateway),
):
    raw = await request.body()

    # 1. Verify authenticity via signature (no bearer token on this endpoint).
    if not gateway.verify_signature(raw, stripe_signature):
        raise invalid_signature()

    # 2. Parse JSON.
    try:
        event = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        raise APIError(400, "400.PAY.1000", "Malformed JSON payload")
    if not isinstance(event, dict) or "id" not in event:
        raise APIError(400, "400.PAY.1000", "Malformed JSON payload")

    # 3. Persist + process (dedup handled inside). Duplicate => idempotent 200.
    try:
        await ingest_event(db, event)
        await db.commit()
    except Exception:
        await db.rollback()
        # Persistence failure; Stripe will retry.
        raise internal_error()

    return WebhookAck(received=True)
