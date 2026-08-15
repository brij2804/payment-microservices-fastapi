"""Business logic for refunds (async)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.errors import bad_request, conflict, not_found, unprocessable
from pay_common.ids import refund_id as new_refund_id

from ..models import Payment, PaymentStatus, Refund, RefundStatus

# Statuses from which a refund can no longer be issued.
_TERMINAL_REFUND_STATES = {PaymentStatus.REFUNDED}


async def issue_refund(
    db: AsyncSession,
    *,
    payment_id: str,
    amount: int | None,
    reason: str | None,
    gateway,
) -> Refund:
    payment = await db.get(Payment, payment_id)
    if payment is None:
        raise not_found("payment_id", "No payment exists with the given id")

    # Must be a captured/successful payment (or already partially refunded).
    if payment.status not in (PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED):
        if payment.status in _TERMINAL_REFUND_STATES:
            raise conflict("payment.status", "Payment already fully refunded")
        raise unprocessable("payment.status", "Payment status is not SUCCEEDED (e.g. still PENDING)")

    remaining = payment.refundable_balance
    if remaining <= 0:
        raise conflict("payment.status", "Payment already fully refunded")

    refund_amount = amount if amount is not None else remaining
    if refund_amount > remaining:
        raise bad_request(details=[("amount", "Exceeds the remaining refundable balance")])

    provider_refund = await gateway.create_refund(
        provider_payment_intent_id=payment.provider_payment_intent_id or "", amount=refund_amount
    )

    refund = Refund(
        refund_id=new_refund_id(),
        payment_id=payment.payment_id,
        amount=refund_amount,
        currency=payment.currency,
        reason=reason,
        status=RefundStatus.REFUND_PENDING,
        provider_refund_id=provider_refund,
    )
    db.add(refund)

    # The refund is confirmed asynchronously via webhook; reflect the pending
    # state on the payment now.
    payment.status = PaymentStatus.REFUND_PENDING
    await db.flush()
    return refund
