from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import Principal, require_customer
from pay_common.errors import not_found

from ..database import get_db
from ..models import Customer, Wallet
from ..schemas import WalletResponse

router = APIRouter(tags=["wallet"])


@router.get("/customers/{id}/wallet", response_model=WalletResponse)
async def get_wallet(
    id: str,
    db: AsyncSession = Depends(get_db),
    _: Principal = Depends(require_customer("id")),
):
    customer = await db.get(Customer, id)
    if customer is None:
        raise not_found("customer_id", "No customer exists with the given id")
    wallet = await db.get(Wallet, id)
    if wallet is None:
        # A known customer with no wallet yet reads as a zero balance.
        return WalletResponse(customer_id=id, balance=0, currency="USD", updated_at=customer.created_at)
    return WalletResponse(
        customer_id=id,
        balance=wallet.balance,
        currency=wallet.currency,
        updated_at=wallet.updated_at,
    )
