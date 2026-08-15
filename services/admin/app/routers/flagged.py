from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import ROLE_ADMIN, ROLE_FRAUD_OPS, Principal, require_roles
from pay_common.errors import bad_request
from pay_common.pagination import Page, pagination_params

from ..database import get_db
from ..models import FlaggedPayment, FlagReason
from ..schemas import FlaggedPaymentItem, FlaggedPaymentListResponse

router = APIRouter(tags=["flagged"])


@router.get("/admin/payments/flagged", response_model=FlaggedPaymentListResponse)
async def list_flagged(
    db: AsyncSession = Depends(get_db),
    _: Principal = Depends(require_roles(ROLE_ADMIN, ROLE_FRAUD_OPS)),
    page: Page = Depends(pagination_params),
    reason: str | None = Query(default=None, description="STRIPE_RADAR_FLAGGED or RECONCILIATION_MISMATCH"),
):
    conditions = []
    if reason is not None:
        try:
            conditions.append(FlaggedPayment.reason == FlagReason(reason))
        except ValueError:
            raise bad_request(
                details=[("reason", "Must be STRIPE_RADAR_FLAGGED or RECONCILIATION_MISMATCH")]
            )

    total = (
        await db.execute(select(func.count()).select_from(FlaggedPayment).where(*conditions))
    ).scalar_one()
    rows = (
        (
            await db.execute(
                select(FlaggedPayment)
                .where(*conditions)
                .order_by(FlaggedPayment.flagged_at.desc())
                .offset(page.offset)
                .limit(page.limit)
            )
        )
        .scalars()
        .all()
    )
    return FlaggedPaymentListResponse(
        flagged_payments=[
            FlaggedPaymentItem(
                payment_id=f.payment_id,
                reason=f.reason.value,
                flagged_at=f.flagged_at,
                amount=f.amount,
                status=f.status,
            )
            for f in rows
        ],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )
