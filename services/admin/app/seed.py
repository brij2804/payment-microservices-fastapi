"""Seed the admin database. Run: ``cd services/admin && python -m app.seed``"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from pay_common.db import make_engine

from .config import settings
from .database import Base
from .models import (
    Dispute,
    DisputeStatus,
    FlaggedPayment,
    FlagReason,
    ReconciliationRun,
    RunStatus,
    utcnow,
)

_sync_engine = make_engine(settings.database_url)


def seed() -> None:
    Base.metadata.create_all(_sync_engine)
    db = Session(_sync_engine)
    try:
        if db.get(Dispute, "dp_7b12e304") is not None:
            print("Admin data already seeded; skipping.")
            return

        now = utcnow()
        db.add_all([
            ReconciliationRun(
                run_id="rec_20260811_0600",
                window_start=now - timedelta(hours=2), window_end=now - timedelta(hours=1),
                status=RunStatus.DISCREPANCIES_FOUND, discrepancies_found=2,
                started_at=now - timedelta(hours=1, minutes=59),
                finished_at=now - timedelta(hours=1, minutes=57),
            ),
            ReconciliationRun(
                run_id="rec_20260811_0500",
                window_start=now - timedelta(hours=3), window_end=now - timedelta(hours=2),
                status=RunStatus.OK, discrepancies_found=0,
                started_at=now - timedelta(hours=2, minutes=59),
                finished_at=now - timedelta(hours=2, minutes=58),
            ),
        ])

        db.add(
            Dispute(
                dispute_id="dp_7b12e304", payment_id="pay_5f2c9a1b",
                status=DisputeStatus.NEEDS_RESPONSE, reason="fraudulent",
                amount=4999, currency="USD",
                evidence_due_by=now + timedelta(days=5), created_at=now,
            )
        )

        db.add_all([
            FlaggedPayment(payment_id="pay_3d81ab02", reason=FlagReason.STRIPE_RADAR_FLAGGED,
                           flagged_at=now, amount=24999, status="PENDING"),
            FlaggedPayment(payment_id="pay_reconmiss", reason=FlagReason.RECONCILIATION_MISMATCH,
                           flagged_at=now - timedelta(hours=1), amount=1200, status="PENDING"),
        ])

        db.commit()
        print("Seeded admin database.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
