from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RunStatus(str, enum.Enum):
    OK = "OK"
    DISCREPANCIES_FOUND = "DISCREPANCIES_FOUND"


class DisputeStatus(str, enum.Enum):
    NEEDS_RESPONSE = "NEEDS_RESPONSE"
    UNDER_REVIEW = "UNDER_REVIEW"
    WON = "WON"
    LOST = "LOST"


class FlagReason(str, enum.Enum):
    STRIPE_RADAR_FLAGGED = "STRIPE_RADAR_FLAGGED"
    RECONCILIATION_MISMATCH = "RECONCILIATION_MISMATCH"


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[RunStatus] = mapped_column(Enum(RunStatus, native_enum=False, length=32))
    discrepancies_found: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Dispute(Base):
    __tablename__ = "disputes"

    dispute_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payment_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[DisputeStatus] = mapped_column(Enum(DisputeStatus, native_enum=False, length=32))
    reason: Mapped[str] = mapped_column(String(64))
    amount: Mapped[int] = mapped_column(Integer)  # minor units
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    evidence_due_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FlaggedPayment(Base):
    """Projection of payments flagged for manual review (by Stripe Radar via
    webhook, or by reconciliation). Read-only surface for ops triage.
    """

    __tablename__ = "flagged_payments"

    payment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reason: Mapped[FlagReason] = mapped_column(Enum(FlagReason, native_enum=False, length=32), index=True)
    flagged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    amount: Mapped[int] = mapped_column(Integer)  # minor units
    status: Mapped[str] = mapped_column(String(32))
