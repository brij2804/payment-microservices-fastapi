"""Redis-backed Idempotency-Key manager for the rewards service."""
from __future__ import annotations

from pay_common.idempotency import CachedResponse, IdempotencyManager, build_store

from ..config import settings

_manager = IdempotencyManager(build_store(settings.redis_url), namespace="rewards")

begin = _manager.begin
complete = _manager.complete
release = _manager.release

__all__ = ["begin", "complete", "release", "CachedResponse"]
