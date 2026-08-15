"""Factory that assembles a service's FastAPI app with shared cross-cutting
concerns wired up consistently (middleware order, error handlers, health check,
startup hooks).
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .errors import install_error_handlers
from .middleware import AcceptJsonMiddleware, CorrelationIdMiddleware

StartupHook = Callable[[], Awaitable[None]]


def create_app(
    title: str,
    domain: str = "PAY",
    version: str = "1.0.0",
    *,
    on_startup: Sequence[StartupHook] | None = None,
    **kwargs,
) -> FastAPI:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    hooks = list(on_startup or [])

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        for hook in hooks:
            await hook()
        yield

    app = FastAPI(title=title, version=version, lifespan=lifespan, **kwargs)

    # Middleware executes in reverse registration order for requests; register
    # Accept first so Correlation-ID (added last) runs outermost and always
    # stamps the response, including 406s.
    app.add_middleware(AcceptJsonMiddleware, domain=domain)
    app.add_middleware(CorrelationIdMiddleware)

    install_error_handlers(app, domain=domain)

    @app.get("/health", tags=["meta"], include_in_schema=False)
    async def health() -> dict:
        return {"status": "ok", "service": title}

    return app
