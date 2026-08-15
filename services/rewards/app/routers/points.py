from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import Principal, require_customer

from ..config import settings
from ..database import get_db
from ..deps import require_idempotency_key
from ..models import LoyaltyAccount
from ..schemas import RedeemRequest, RedeemResponse
from ..services import idempotency
from ..services.points_service import redeem_points

router = APIRouter(tags=["points"])


@router.post(
    "/customers/{id}/points/redeem",
    response_model=RedeemResponse,
    status_code=status.HTTP_200_OK,
)
async def redeem(
    id: str,
    body: RedeemRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    # Token subject must match the customer (no service override for redemption).
    _: Principal = Depends(require_customer("id", allow_service=False)),
    idem_key: str = Depends(require_idempotency_key),
):
    payload = body.model_dump(mode="json")
    endpoint = f"POST /customers/{id}/points/redeem"
    cached = await idempotency.begin(idem_key, endpoint, payload)
    if cached is not None:
        response.status_code = cached.status
        return cached.body

    try:
        redemption = await redeem_points(
            db,
            customer_id=id,
            points=body.points,
            order_id=body.order_id,
            conversion_rate=settings.points_conversion_rate,
            default_currency=settings.default_currency,
        )
        loyalty = await db.get(LoyaltyAccount, id)
        result = RedeemResponse(
            customer_id=id,
            points_redeemed=redemption.points,
            value_credited=redemption.value_credited,
            currency=redemption.currency,
            remaining_points=loyalty.points_balance if loyalty else 0,
        )
        body_out = result.model_dump(mode="json")
        await db.commit()
    except Exception:
        await db.rollback()
        await idempotency.release(idem_key, endpoint)
        raise

    await idempotency.complete(idem_key, endpoint, payload, status.HTTP_200_OK, body_out)
    return body_out
