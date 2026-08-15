"""Redis-backed Idempotency-Key manager for the payments service.

A module-level :class:`IdempotencyManager` bound to this service's namespace and
the configured Redis (or in-memory fallback). Routers call
``await idempotency.begin(...) / complete(...) / release(...)``.
"""
from __future__ import annotations

from pay_common.idempotency import (
    CachedResponse,
    IdempotencyManager,
    build_store,
)

from ..config import settings

_manager = IdempotencyManager(build_store(settings.redis_url), namespace="payments")

begin = _manager.begin
complete = _manager.complete
release = _manager.release

__all__ = ["begin", "complete", "release", "CachedResponse"]
