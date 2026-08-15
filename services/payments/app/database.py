from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase

from pay_common.db import (
    async_session_dependency,
    make_async_engine,
    make_async_session_factory,
)

from .config import settings


class Base(DeclarativeBase):
    pass


engine = make_async_engine(settings.database_url, echo=settings.sql_echo)
SessionLocal = make_async_session_factory(engine)
get_db = async_session_dependency(SessionLocal)
