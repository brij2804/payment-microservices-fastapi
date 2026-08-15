"""Async SQLAlchemy engine/session helpers shared by all services.

Each service owns its own database (true microservice isolation) but the wiring
is identical, so it lives here. The application layer runs fully async
(``AsyncSession`` + ``asyncpg`` / ``aiosqlite``). Alembic migrations run
synchronously, so :func:`to_sync_url` derives a sync driver URL for them.

A single canonical ``DATABASE_URL`` is accepted in any of these forms and
normalized as needed:

* ``postgresql+asyncpg://...`` / ``postgresql://...`` / ``postgresql+psycopg://...``
* ``sqlite+aiosqlite:///...`` / ``sqlite:///...``
"""
from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker


# --- URL normalization ----------------------------------------------------- #


def to_async_url(url: str) -> str:
    """Return an async-driver form of ``url`` for the application layer."""
    if url.startswith("postgresql+asyncpg"):
        return url
    if url.startswith("postgresql+psycopg"):
        return url.replace("postgresql+psycopg", "postgresql+asyncpg", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+asyncpg://", 1)
    if url.startswith("sqlite+aiosqlite"):
        return url
    if url.startswith("sqlite://"):
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    return url


def to_sync_url(url: str) -> str:
    """Return a sync-driver form of ``url`` (used by Alembic)."""
    if "+asyncpg" in url:
        return url.replace("+asyncpg", "+psycopg")
    if "+aiosqlite" in url:
        return url.replace("+aiosqlite", "")
    return url


# --- Async (application) --------------------------------------------------- #


def make_async_engine(database_url: str, echo: bool = False):
    async_url = to_async_url(database_url)
    return create_async_engine(async_url, echo=echo, future=True)


async def create_all(engine, metadata) -> None:
    """Create all tables for ``metadata`` on the async ``engine``.

    Used at service startup in place of a migration tool. For production you
    would front this with a schema-migration step; here it keeps the services
    runnable with zero setup.
    """
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)


def make_async_session_factory(engine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False so ORM attributes remain accessible after commit
    # without triggering a lazy (and now illegal) synchronous DB round-trip.
    return async_sessionmaker(
        bind=engine, expire_on_commit=False, autoflush=False, class_=AsyncSession
    )


def async_session_dependency(session_factory: async_sessionmaker[AsyncSession]):
    """Build a FastAPI dependency yielding an ``AsyncSession``."""

    async def _get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    return _get_session


# --- Sync (migrations / tooling / test setup) ------------------------------ #


def make_engine(database_url: str, echo: bool = False):
    sync_url = to_sync_url(database_url)
    connect_args = {}
    if sync_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    return create_engine(sync_url, echo=echo, future=True, connect_args=connect_args)


def make_session_factory(engine) -> sessionmaker:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, class_=Session, future=True)


def session_dependency(session_factory: sessionmaker):
    def _get_session() -> Iterator[Session]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    return _get_session
