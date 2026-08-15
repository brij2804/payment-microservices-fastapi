from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from pay_common.timeutil import IsoDatetime


# --- GET /customers/{id}/wallet -------------------------------------------- #


class WalletResponse(BaseModel):
    customer_id: str
    balance: int
    currency: str
    updated_at: IsoDatetime


# --- POST /customers/{id}/points/redeem ------------------------------------ #


class RedeemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    points: int = Field(..., gt=0, description="Number of points to redeem (positive integer).")
    order_id: str | None = Field(default=None, description="Apply redeemed value to this order.")


class RedeemResponse(BaseModel):
    customer_id: str
    points_redeemed: int
    value_credited: int
    currency: str
    remaining_points: int


# --- GET /customers/{id}/offers -------------------------------------------- #


class OfferItem(BaseModel):
    offer_id: str
    title: str
    discount_type: str
    discount_value: int
    card_brand: str
    expires_at: IsoDatetime


class OffersResponse(BaseModel):
    offers: list[OfferItem]
