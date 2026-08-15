"""Stripe webhook ingestion + (async stand-in for) async processing.

The spec requires the endpoint to: verify the signature, deduplicate by event
id, persist the raw event to ``payment_events``, and hand off to the internal
pipeline. Here we persist the event and apply the state transition inline; in a
real deployment the transition would happen on a worker consuming the queue.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models import Payment, PaymentStatus, PaymentEvent, RefundStatus

HANDLED_TYPES = {
    "payment_intent.succeeded",
    "payment_intent.payment_failed",
    "charge.refunded",
    "charge.dispute.created",
}


async def ingest_event(db: AsyncSession, event: dict) -> bool:
    """Persist and process an event. Returns False if it was a duplicate no-op."""
    event_id = event.get("id")
    event_type = event.get("type", "")

    existing = (
        await db.execute(select(PaymentEvent).where(PaymentEvent.event_id == event_id))
    ).scalar_one_or_none()
    if existing is not None:
        # Idempotent no-op: already ingested. Stripe should stop retrying.
        return False

    record = PaymentEvent(event_id=event_id, type=event_type, payload=event, processed=False)
    db.add(record)
    await db.flush()

    if event_type in HANDLED_TYPES:
        await _process(db, event_type, event.get("data", {}).get("object", {}))
    record.processed = True
    await db.flush()
    return True


async def _find_payment(db: AsyncSession, obj: dict) -> Payment | None:
    intent_id = obj.get("payment_intent") or obj.get("id")
    if not intent_id:
        return None
    # Eager-load relationships we touch below (async forbids lazy loads).
    return (
        await db.execute(
            select(Payment)
            .where(Payment.provider_payment_intent_id == intent_id)
            .options(selectinload(Payment.refunds), selectinload(Payment.order))
        )
    ).scalar_one_or_none()


async def _process(db: AsyncSession, event_type: str, obj: dict) -> None:
    payment = await _find_payment(db, obj)
    if payment is None:
        return

    if event_type == "payment_intent.succeeded":
        if payment.status in (PaymentStatus.PENDING, PaymentStatus.INITIATED, PaymentStatus.REQUIRES_ACTION):
            payment.status = PaymentStatus.SUCCEEDED
            if payment.order is not None:
                from ..models import OrderStatus

                payment.order.status = OrderStatus.PAID

    elif event_type == "payment_intent.payment_failed":
        payment.status = PaymentStatus.FAILED

    elif event_type == "charge.refunded":
        amount_refunded = obj.get("amount_refunded")
        if amount_refunded is not None:
            payment.refunded_amount = amount_refunded
        else:
            payment.refunded_amount = payment.amount
        # Confirm any pending refunds for this payment.
        for refund in payment.refunds:
            if refund.status == RefundStatus.REFUND_PENDING:
                refund.status = RefundStatus.REFUNDED
        payment.status = (
            PaymentStatus.REFUNDED
            if payment.refunded_amount >= payment.amount
            else PaymentStatus.PARTIALLY_REFUNDED
        )

    elif event_type == "charge.dispute.created":
        payment.status = PaymentStatus.DISPUTED

    await db.flush()
