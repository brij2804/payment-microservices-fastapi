from __future__ import annotations

from pydantic import BaseModel

from pay_common.timeutil import IsoDatetime


# --- GET /admin/reconciliation/runs ---------------------------------------- #


class ReconciliationRunItem(BaseModel):
    run_id: str
    window_start: IsoDatetime
    window_end: IsoDatetime
    status: str
    discrepancies_found: int
    started_at: IsoDatetime
    finished_at: IsoDatetime | None = None


class ReconciliationRunListResponse(BaseModel):
    runs: list[ReconciliationRunItem]
    page: int
    page_size: int
    total: int


# --- GET /admin/disputes/{id} ---------------------------------------------- #


class DisputeResponse(BaseModel):
    dispute_id: str
    payment_id: str
    status: str
    reason: str
    amount: int
    currency: str
    evidence_due_by: IsoDatetime | None = None
    created_at: IsoDatetime


# --- GET /admin/payments/flagged ------------------------------------------- #


class FlaggedPaymentItem(BaseModel):
    payment_id: str
    reason: str
    flagged_at: IsoDatetime
    amount: int
    status: str


class FlaggedPaymentListResponse(BaseModel):
    flagged_payments: list[FlaggedPaymentItem]
    page: int
    page_size: int
    total: int
