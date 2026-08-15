from __future__ import annotations

import os
import uuid
from datetime import timedelta

import pytest

os.environ["REWARDS_DATABASE_URL"] = "sqlite+aiosqlite:///./test_rewards.db"
os.environ["POINTS_CONVERSION_RATE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from pay_common.auth import ROLE_SERVICE, mint_token  # noqa: E402
from pay_common.db import make_engine  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base  # noqa: E402
from app.main import app  # noqa: E402
from app import models  # noqa: E402

CUSTOMER_A = "cus_9a3f11b2"
CUSTOMER_B = "cus_7c40de55"

sync_engine = make_engine(settings.database_url)


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(sync_engine)
    Base.metadata.create_all(sync_engine)
    db = Session(sync_engine)
    try:
        now = models.utcnow()
        db.add_all([
            models.Customer(customer_id=CUSTOMER_A, display_name="Ada"),
            models.Customer(customer_id=CUSTOMER_B, display_name="Boris"),
        ])
        db.add_all([
            models.Wallet(customer_id=CUSTOMER_A, balance=1500, currency="USD"),
        ])
        db.add_all([
            models.LoyaltyAccount(customer_id=CUSTOMER_A, points_balance=1700),
            models.LoyaltyAccount(customer_id=CUSTOMER_B, points_balance=100),
        ])
        db.add(models.OrderRef(order_id="ord_8f3a1c2e", customer_id=CUSTOMER_A))
        db.add_all([
            models.Offer(offer_id="off_active", customer_id=CUSTOMER_A, title="10% off with Visa",
                         discount_type=models.DiscountType.percentage, discount_value=10,
                         card_brand="visa", expires_at=now + timedelta(days=30), active=True),
            models.Offer(offer_id="off_expired", customer_id=CUSTOMER_A, title="Old",
                         discount_type=models.DiscountType.fixed, discount_value=5,
                         card_brand="visa", expires_at=now - timedelta(days=1), active=True),
        ])
        db.commit()
    finally:
        db.close()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def auth(subject=CUSTOMER_A, roles=None):
    return {"Authorization": f"Bearer {mint_token(subject, roles or [])}"}


def service_auth():
    return {"Authorization": f"Bearer {mint_token('svc_1', [ROLE_SERVICE])}"}


def idem():
    return {"Idempotency-Key": str(uuid.uuid4())}
