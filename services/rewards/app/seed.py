"""Seed the rewards database. Run: ``cd services/rewards && python -m app.seed``"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from pay_common.db import make_engine

from .config import settings
from .database import Base
from .models import (
    Customer,
    DiscountType,
    LoyaltyAccount,
    Offer,
    OrderRef,
    Wallet,
    utcnow,
)

CUSTOMER_A = "cus_9a3f11b2"
CUSTOMER_B = "cus_7c40de55"

_sync_engine = make_engine(settings.database_url)


def seed() -> None:
    Base.metadata.create_all(_sync_engine)
    db = Session(_sync_engine)
    try:
        if db.get(Customer, CUSTOMER_A) is not None:
            print("Rewards data already seeded; skipping.")
            return

        now = utcnow()
        db.add_all([
            Customer(customer_id=CUSTOMER_A, display_name="Ada Customer"),
            Customer(customer_id=CUSTOMER_B, display_name="Boris Customer"),
        ])
        db.add_all([
            Wallet(customer_id=CUSTOMER_A, balance=1500, currency="USD"),
            Wallet(customer_id=CUSTOMER_B, balance=0, currency="USD"),
        ])
        db.add_all([
            LoyaltyAccount(customer_id=CUSTOMER_A, points_balance=1700),
            LoyaltyAccount(customer_id=CUSTOMER_B, points_balance=200),
        ])
        db.add_all([
            OrderRef(order_id="ord_8f3a1c2e", customer_id=CUSTOMER_A),
            OrderRef(order_id="ord_1b2c3d4e", customer_id=CUSTOMER_A),
            OrderRef(order_id="ord_9z8y7x6w", customer_id=CUSTOMER_B),
        ])
        db.add_all([
            Offer(offer_id="off_3c81a920", customer_id=CUSTOMER_A, title="10% off with Visa",
                  discount_type=DiscountType.percentage, discount_value=10, card_brand="visa",
                  expires_at=now + timedelta(days=30), active=True),
            Offer(offer_id="off_expired1", customer_id=CUSTOMER_A, title="Expired promo",
                  discount_type=DiscountType.fixed, discount_value=500, card_brand="visa",
                  expires_at=now - timedelta(days=1), active=True),
        ])
        db.commit()
        print("Seeded rewards database.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
