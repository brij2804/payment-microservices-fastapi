from __future__ import annotations

from pay_common.app_factory import create_app
from pay_common.db import create_all

from .database import Base, engine
from .routers import payments, transactions, webhooks

# Import models so every table is registered on Base.metadata before create_all.
from . import models  # noqa: F401


async def _init_models() -> None:
    await create_all(engine, Base.metadata)


app = create_app("payments-service", domain="PAY", version="1.0.0", on_startup=[_init_models])

app.include_router(payments.router)
app.include_router(transactions.router)
app.include_router(webhooks.router)
