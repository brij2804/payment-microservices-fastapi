from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import ROLE_ADMIN, ROLE_FINANCE_OPS, Principal, require_roles
from pay_common.errors import not_found

from ..database import get_db
from ..models import Dispute
from ..schemas import DisputeResponse

router = APIRouter(tags=["disputes"])


@router.get("/admin/disputes/{id}", response_model=DisputeResponse)
async def get_dispute(
    id: str,
    db: AsyncSession = Depends(get_db),
    _: Principal = Depends(require_roles(ROLE_ADMIN, ROLE_FINANCE_OPS)),
):
    dispute = await db.get(Dispute, id)
    if dispute is None:
        raise not_found("dispute_id", "No dispute exists with the given id")
    return DisputeResponse(
        dispute_id=dispute.dispute_id,
        payment_id=dispute.payment_id,
        status=dispute.status.value,
        reason=dispute.reason,
        amount=dispute.amount,
        currency=dispute.currency,
        evidence_due_by=dispute.evidence_due_by,
        created_at=dispute.created_at,
    )
