from __future__ import annotations

from pay_common.app_factory import create_app
from pay_common.db import create_all

from .database import Base, engine
from .routers import offers, points, wallet

# Import models so every table is registered on Base.metadata before create_all.
from . import models  # noqa: F401


async def _init_models() -> None:
    await create_all(engine, Base.metadata)


app = create_app("rewards-service", domain="PAY", version="1.0.0", on_startup=[_init_models])

app.include_router(wallet.router)
app.include_router(points.router)
app.include_router(offers.router)
