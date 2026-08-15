from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import Principal, require_customer
from pay_common.errors import not_found

from ..database import get_db
from ..models import Customer, Offer
from ..schemas import OfferItem, OffersResponse

router = APIRouter(tags=["offers"])


@router.get("/customers/{id}/offers", response_model=OffersResponse)
async def get_offers(
    id: str,
    db: AsyncSession = Depends(get_db),
    _: Principal = Depends(require_customer("id")),
):
    customer = await db.get(Customer, id)
    if customer is None:
        raise not_found("customer_id", "No customer exists with the given id")

    now = datetime.now(timezone.utc)
    rows = (
        (
            await db.execute(
                select(Offer)
                .where(Offer.customer_id == id, Offer.active.is_(True), Offer.expires_at > now)
                .order_by(Offer.expires_at.asc())
            )
        )
        .scalars()
        .all()
    )
    # Empty list (not an error) when no offers are active.
    return OffersResponse(
        offers=[
            OfferItem(
                offer_id=o.offer_id,
                title=o.title,
                discount_type=o.discount_type.value,
                discount_value=o.discount_value,
                card_brand=o.card_brand,
                expires_at=o.expires_at,
            )
            for o in rows
        ]
    )
