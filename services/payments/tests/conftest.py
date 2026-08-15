from __future__ import annotations

import os
import uuid

import pytest

# Point the service at an isolated SQLite file BEFORE importing app modules.
# The app runs async (aiosqlite); test setup/seed uses a sync engine on the
# same file (TestClient drives requests on its own event loop).
os.environ["PAYMENTS_DATABASE_URL"] = "sqlite+aiosqlite:///./test_payments.db"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from pay_common.auth import (  # noqa: E402
    ROLE_ADMIN,
    ROLE_CUSTOMER_SERVICE,
    ROLE_SERVICE,
    mint_token,
)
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
        db.add_all([
            models.Order(order_id="ord_payable", customer_id=CUSTOMER_A, amount=4999, currency="USD",
                         status=models.OrderStatus.AWAITING_PAYMENT),
            models.Order(order_id="ord_paid", customer_id=CUSTOMER_A, amount=1000, currency="USD",
                         status=models.OrderStatus.PAID),
        ])
        db.add(models.Payment(payment_id="pay_success", order_id="ord_paid", customer_id=CUSTOMER_A,
                              status=models.PaymentStatus.SUCCEEDED, amount=1000, currency="USD",
                              card_brand="visa", card_last4="4242",
                              provider_payment_intent_id="pi_success"))
        db.commit()
    finally:
        db.close()
    # Reset the shared Stripe circuit breaker so failure tests don't leak state.
    from app.deps import get_gateway

    get_gateway().breaker.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def auth(subject=CUSTOMER_A, roles=None):
    return {"Authorization": f"Bearer {mint_token(subject, roles or [])}"}


def admin_auth():
    return {"Authorization": f"Bearer {mint_token('admin_1', [ROLE_ADMIN])}"}


def cs_auth():
    return {"Authorization": f"Bearer {mint_token('agent_1', [ROLE_CUSTOMER_SERVICE])}"}


def service_auth():
    return {"Authorization": f"Bearer {mint_token('svc_1', [ROLE_SERVICE])}"}


def idem():
    return {"Idempotency-Key": str(uuid.uuid4())}
