from __future__ import annotations

import os
from datetime import timedelta

import pytest

os.environ["ADMIN_DATABASE_URL"] = "sqlite+aiosqlite:///./test_admin.db"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from pay_common.auth import (  # noqa: E402
    ROLE_ADMIN,
    ROLE_FINANCE_OPS,
    ROLE_FRAUD_OPS,
    mint_token,
)
from pay_common.db import make_engine  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base  # noqa: E402
from app.main import app  # noqa: E402
from app import models  # noqa: E402

sync_engine = make_engine(settings.database_url)


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(sync_engine)
    Base.metadata.create_all(sync_engine)
    db = Session(sync_engine)
    try:
        now = models.utcnow()
        db.add_all([
            models.ReconciliationRun(run_id="rec_1", window_start=now - timedelta(hours=2),
                                     window_end=now - timedelta(hours=1),
                                     status=models.RunStatus.DISCREPANCIES_FOUND, discrepancies_found=2,
                                     started_at=now - timedelta(hours=1), finished_at=now),
            models.ReconciliationRun(run_id="rec_2", window_start=now - timedelta(hours=4),
                                     window_end=now - timedelta(hours=3),
                                     status=models.RunStatus.OK, discrepancies_found=0,
                                     started_at=now - timedelta(hours=3), finished_at=now),
        ])
        db.add(models.Dispute(dispute_id="dp_7b12e304", payment_id="pay_5f2c9a1b",
                              status=models.DisputeStatus.NEEDS_RESPONSE, reason="fraudulent",
                              amount=4999, currency="USD", evidence_due_by=now + timedelta(days=5)))
        db.add_all([
            models.FlaggedPayment(payment_id="pay_radar", reason=models.FlagReason.STRIPE_RADAR_FLAGGED,
                                  flagged_at=now, amount=24999, status="PENDING"),
            models.FlaggedPayment(payment_id="pay_recon", reason=models.FlagReason.RECONCILIATION_MISMATCH,
                                  flagged_at=now - timedelta(hours=1), amount=1200, status="PENDING"),
        ])
        db.commit()
    finally:
        db.close()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def admin_auth():
    return {"Authorization": f"Bearer {mint_token('admin_1', [ROLE_ADMIN])}"}


def finance_auth():
    return {"Authorization": f"Bearer {mint_token('fin_1', [ROLE_FINANCE_OPS])}"}


def fraud_auth():
    return {"Authorization": f"Bearer {mint_token('fraud_1', [ROLE_FRAUD_OPS])}"}


def customer_auth():
    return {"Authorization": f"Bearer {mint_token('cus_9a3f11b2', [])}"}
