from __future__ import annotations

from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import ROLE_ADMIN, ROLE_FINANCE_OPS, Principal, require_roles
from pay_common.errors import bad_request
from pay_common.pagination import Page, pagination_params

from ..database import get_db
from ..models import ReconciliationRun, RunStatus
from ..schemas import ReconciliationRunItem, ReconciliationRunListResponse

router = APIRouter(tags=["reconciliation"])


@router.get("/admin/reconciliation/runs", response_model=ReconciliationRunListResponse)
async def list_runs(
    db: AsyncSession = Depends(get_db),
    _: Principal = Depends(require_roles(ROLE_ADMIN, ROLE_FINANCE_OPS)),
    page: Page = Depends(pagination_params),
    from_: date | None = Query(default=None, alias="from"),
    to: date | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
):
    conditions = []
    if from_ is not None:
        conditions.append(ReconciliationRun.window_start >= datetime.combine(from_, time.min, tzinfo=timezone.utc))
    if to is not None:
        conditions.append(ReconciliationRun.window_start <= datetime.combine(to, time.max, tzinfo=timezone.utc))
    if status_filter is not None:
        try:
            conditions.append(ReconciliationRun.status == RunStatus(status_filter))
        except ValueError:
            raise bad_request(details=[("status", "Must be one of: OK, DISCREPANCIES_FOUND")])

    total = (
        await db.execute(select(func.count()).select_from(ReconciliationRun).where(*conditions))
    ).scalar_one()
    rows = (
        (
            await db.execute(
                select(ReconciliationRun)
                .where(*conditions)
                .order_by(ReconciliationRun.started_at.desc())
                .offset(page.offset)
                .limit(page.limit)
            )
        )
        .scalars()
        .all()
    )
    return ReconciliationRunListResponse(
        runs=[
            ReconciliationRunItem(
                run_id=r.run_id,
                window_start=r.window_start,
                window_end=r.window_end,
                status=r.status.value,
                discrepancies_found=r.discrepancies_found,
                started_at=r.started_at,
                finished_at=r.finished_at,
            )
            for r in rows
        ],
        page=page.page,
        page_size=page.page_size,
        total=total,
    )
