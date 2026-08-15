"""Business logic for loyalty-point redemption (async)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.errors import not_found, unprocessable

from ..models import Customer, LoyaltyAccount, OrderRef, PointsRedemption, Wallet


async def redeem_points(
    db: AsyncSession,
    *,
    customer_id: str,
    points: int,
    order_id: str | None,
    conversion_rate: int,
    default_currency: str,
) -> PointsRedemption:
    customer = await db.get(Customer, customer_id)
    if customer is None:
        raise not_found("customer_id", "customer_id or order_id does not exist")

    if order_id is not None:
        order = await db.get(OrderRef, order_id)
        if order is None or order.customer_id != customer_id:
            raise not_found("customer_id", "customer_id or order_id does not exist")

    loyalty = await db.get(LoyaltyAccount, customer_id)
    if loyalty is None:
        loyalty = LoyaltyAccount(customer_id=customer_id, points_balance=0)
        db.add(loyalty)
        await db.flush()

    if points > loyalty.points_balance:
        raise unprocessable("points", "Insufficient points balance for the requested redemption")

    value_credited = points * conversion_rate
    loyalty.points_balance -= points

    currency = default_currency
    if order_id is None:
        # Apply to general wallet/store-credit balance.
        wallet = await db.get(Wallet, customer_id)
        if wallet is None:
            wallet = Wallet(customer_id=customer_id, balance=0, currency=default_currency)
            db.add(wallet)
            await db.flush()
        wallet.balance += value_credited
        currency = wallet.currency
    # else: value is applied as a direct discount on the order (recorded below;
    # order-side application is the payments/orders service's concern).

    redemption = PointsRedemption(
        customer_id=customer_id,
        points=points,
        value_credited=value_credited,
        currency=currency,
        order_id=order_id,
    )
    db.add(redemption)
    await db.flush()
    return redemption
