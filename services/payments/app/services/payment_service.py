"""Business logic for initiating payments (async)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.errors import not_found, payment_required, unprocessable
from pay_common.money import is_valid_currency

from ..models import Order, OrderStatus, Payment, PaymentStatus
from .stripe_gateway import StripeGateway

# Order states from which a payment may be initiated.
_PAYABLE_ORDER_STATES = {OrderStatus.CREATED, OrderStatus.AWAITING_PAYMENT}


async def initiate_payment(
    db: AsyncSession,
    *,
    caller_subject: str,
    order_id: str,
    payment_method_id: str,
    amount: int,
    currency: str,
    gateway: StripeGateway,
) -> Payment:
    if not is_valid_currency(currency):
        raise unprocessable("currency", "Unsupported currency", message="Badly formed request")

    order = await db.get(Order, order_id)
    if order is None or order.customer_id != caller_subject:
        # Ownership failures are reported as 404 per the spec (does not exist or
        # does not belong to the caller).
        raise not_found("order_id", "order_id does not exist or does not belong to the caller")

    if order.status not in _PAYABLE_ORDER_STATES:
        raise unprocessable("order.status", "Order is already paid or cancelled")

    payment = Payment(
        payment_id=_new_payment_id(),
        order_id=order.order_id,
        customer_id=order.customer_id,
        amount=amount,
        currency=currency.upper(),
        status=PaymentStatus.INITIATED,
        payment_method_id=payment_method_id,
    )
    db.add(payment)
    await db.flush()

    result = await gateway.create_and_confirm_intent(
        amount=amount, currency=currency, payment_method_id=payment_method_id
    )
    payment.provider_payment_intent_id = result.provider_payment_intent_id
    payment.card_brand = result.card_brand
    payment.card_last4 = result.card_last4

    if result.status == "failed":
        payment.status = PaymentStatus.FAILED
        await db.flush()
        raise payment_required()

    if result.status == "requires_action":
        payment.status = PaymentStatus.REQUIRES_ACTION
        payment.client_secret = result.client_secret
    else:
        # Provisional; authoritative SUCCEEDED/FAILED arrives via webhook.
        payment.status = PaymentStatus.PENDING
        payment.client_secret = None

    await db.flush()
    return payment


def _new_payment_id() -> str:
    from pay_common.ids import payment_id

    return payment_id()
