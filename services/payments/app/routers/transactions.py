from __future__ import annotations

from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import Principal, require_customer
from pay_common.errors import not_found
from pay_common.pagination import Page, pagination_params

from ..database import get_db
from ..models import Order, Payment
from ..schemas import TransactionItem, TransactionListResponse

router = APIRouter(tags=["transactions"])


async def _customer_exists(db: AsyncSession, customer_id: str) -> bool:
    result = await db.execute(
        select(Order.order_id).where(Order.customer_id == customer_id).limit(1)
    )
    return result.first() is not None


@router.get("/customers/{id}/transactions", response_model=TransactionListResponse)
async def list_transactions(
    id: str,
    db: AsyncSession = Depends(get_db),
    _: Principal = Depends(require_customer("id")),
    page: Page = Depends(pagination_params),
    from_: date | None = Query(default=None, alias="from", description="On or after this date."),
    to: date | None = Query(default=None, description="On or before this date."),
):
    if not await _customer_exists(db, id):
        raise not_found("customer_id", "No customer exists with the given id")

    conditions = [Payment.customer_id == id]
    if from_ is not None:
        conditions.append(Payment.created_at >= datetime.combine(from_, time.min, tzinfo=timezone.utc))
    if to is not None:
        conditions.append(Payment.created_at <= datetime.combine(to, time.max, tzinfo=timezone.utc))

    total = (
        await db.execute(select(func.count()).select_from(Payment).where(*conditions))
    ).scalar_one()
    rows = (
        (
            await db.execute(
                select(Payment)
                .where(*conditions)
                .order_by(Payment.created_at.desc())
                .offset(page.offset)
                .limit(page.limit)
            )
        )
        .scalars()
        .all()
    )
    return TransactionListResponse(
        transactions=[
            TransactionItem(
                payment_id=p.payment_id,
                order_id=p.order_id,
                amount=p.amount,
                currency=p.currency,
                status=p.status.value,
                created_at=p.created_at,
            )
            for p in rows
        ],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )
