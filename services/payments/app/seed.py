"""Seed the payments database with sample data.

Run after migrations::

    cd services/payments && python -m app.seed

Prints a few ready-to-use bearer tokens for manual testing.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from pay_common.auth import ROLE_ADMIN, ROLE_CUSTOMER_SERVICE, ROLE_SERVICE, mint_token
from pay_common.db import make_engine

from .config import settings
from .database import Base
from .models import (
    Order,
    OrderStatus,
    Payment,
    PaymentStatus,
    Refund,
    RefundStatus,
    utcnow,
)

CUSTOMER_A = "cus_9a3f11b2"
CUSTOMER_B = "cus_7c40de55"

# Seeding runs synchronously against a sync-driver engine on the same database.
_sync_engine = make_engine(settings.database_url)


def seed() -> None:
    Base.metadata.create_all(_sync_engine)  # harmless if migrations already ran
    db = Session(_sync_engine)
    try:
        if db.get(Order, "ord_8f3a1c2e") is not None:
            print("Payments data already seeded; skipping.")
            return

        orders = [
            Order(order_id="ord_8f3a1c2e", customer_id=CUSTOMER_A, amount=4999, currency="USD",
                  status=OrderStatus.PAID, shipped=True),
            Order(order_id="ord_1b2c3d4e", customer_id=CUSTOMER_A, amount=2500, currency="USD",
                  status=OrderStatus.AWAITING_PAYMENT),
            Order(order_id="ord_9z8y7x6w", customer_id=CUSTOMER_B, amount=15000, currency="USD",
                  status=OrderStatus.AWAITING_PAYMENT),
            Order(order_id="ord_flagged01", customer_id=CUSTOMER_B, amount=24999, currency="USD",
                  status=OrderStatus.AWAITING_PAYMENT),
        ]
        db.add_all(orders)

        now = utcnow()
        payments = [
            Payment(payment_id="pay_5f2c9a1b", order_id="ord_8f3a1c2e", customer_id=CUSTOMER_A,
                    status=PaymentStatus.SUCCEEDED, amount=4999, currency="USD",
                    card_brand="visa", card_last4="4242",
                    provider_payment_intent_id="pi_seed_success",
                    created_at=now - timedelta(days=4), updated_at=now - timedelta(days=4)),
            Payment(payment_id="pay_pending22", order_id="ord_9z8y7x6w", customer_id=CUSTOMER_B,
                    status=PaymentStatus.PENDING, amount=15000, currency="USD",
                    card_brand="mastercard", card_last4="5555",
                    provider_payment_intent_id="pi_seed_pending",
                    created_at=now - timedelta(days=1), updated_at=now - timedelta(days=1)),
            Payment(payment_id="pay_3d81ab02", order_id="ord_flagged01", customer_id=CUSTOMER_B,
                    status=PaymentStatus.PENDING, amount=24999, currency="USD",
                    card_brand="amex", card_last4="0005",
                    provider_payment_intent_id="pi_seed_flagged",
                    flagged=True, flagged_reason="STRIPE_RADAR_FLAGGED", flagged_at=now,
                    created_at=now, updated_at=now),
        ]
        db.add_all(payments)

        db.add(
            Refund(refund_id="re_8a2f91c3", payment_id="pay_5f2c9a1b", amount=1000, currency="USD",
                   reason="requested_by_customer", status=RefundStatus.REFUNDED,
                   provider_refund_id="re_seed_1")
        )
        # Reflect the partial refund on the payment.
        p = db.get(Payment, "pay_5f2c9a1b")
        p.refunded_amount = 1000
        p.status = PaymentStatus.PARTIALLY_REFUNDED

        db.commit()
        print("Seeded payments database.")
        _print_tokens()
    finally:
        db.close()


def _print_tokens() -> None:
    print("\nSample bearer tokens (dev only):")
    print(f"  customer A ({CUSTOMER_A}): {mint_token(CUSTOMER_A)}")
    print(f"  customer B ({CUSTOMER_B}): {mint_token(CUSTOMER_B)}")
    print(f"  customer-service:          {mint_token('agent_1', [ROLE_CUSTOMER_SERVICE])}")
    print(f"  admin:                     {mint_token('admin_1', [ROLE_ADMIN])}")
    print(f"  service:                   {mint_token('svc_1', [ROLE_SERVICE])}")


if __name__ == "__main__":
    seed()
