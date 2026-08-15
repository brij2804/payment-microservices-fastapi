"""Idempotency-Key handling backed by Redis (with an in-memory fallback).

State-changing endpoints must be safe to retry. The specs require:

* a replay with the **same** payload returns the original cached result;
* a replay with a **different** payload returns ``409``.

Storage lives in Redis so idempotency is shared across all replicas of a service
(the DB is no longer involved). If no ``REDIS_URL`` is configured the store
falls back to an in-process dict, which keeps local dev and tests runnable with
zero setup (single-process only).

Flow (reserve → complete), which also makes *concurrent* duplicates safe:

1. :func:`begin` atomically reserves the key (Redis ``SET NX``). It returns the
   cached response on a completed replay, ``None`` when the caller may proceed,
   and raises ``409`` on a payload mismatch or an in-flight duplicate.
2. On success the caller calls :func:`complete` to store the result (with TTL).
3. On failure the caller calls :func:`release` so the key can be retried.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Protocol

from .errors import conflict

# A reservation lives briefly (a request in flight); a completed result is kept
# long enough to absorb client retries.
RESERVE_TTL_SECONDS = 60
RESULT_TTL_SECONDS = 24 * 60 * 60


def hash_payload(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass
class CachedResponse:
    status: int
    body: dict


# --- Storage backends ------------------------------------------------------ #


class KeyValueStore(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool: ...
    async def set(self, key: str, value: str, ttl: int) -> None: ...
    async def delete(self, key: str) -> None: ...


class InMemoryStore:
    """Process-local fallback. Not shared across replicas — dev/tests only."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}
        self._lock = asyncio.Lock()

    def _live(self, key: str) -> str | None:
        item = self._data.get(key)
        if item is None:
            return None
        value, expires_at = item
        if expires_at and expires_at < time.monotonic():
            self._data.pop(key, None)
            return None
        return value

    async def get(self, key: str) -> str | None:
        async with self._lock:
            return self._live(key)

    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool:
        async with self._lock:
            if self._live(key) is not None:
                return False
            self._data[key] = (value, time.monotonic() + ttl)
            return True

    async def set(self, key: str, value: str, ttl: int) -> None:
        async with self._lock:
            self._data[key] = (value, time.monotonic() + ttl)

    async def delete(self, key: str) -> None:
        async with self._lock:
            self._data.pop(key, None)


class RedisStore:
    """Redis-backed store shared across all replicas of a service."""

    def __init__(self, client) -> None:
        self._client = client

    async def get(self, key: str) -> str | None:
        value = await self._client.get(key)
        if value is None:
            return None
        return value.decode() if isinstance(value, (bytes, bytearray)) else value

    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool:
        return bool(await self._client.set(key, value, nx=True, ex=ttl))

    async def set(self, key: str, value: str, ttl: int) -> None:
        await self._client.set(key, value, ex=ttl)

    async def delete(self, key: str) -> None:
        await self._client.delete(key)


def build_store(redis_url: str | None) -> KeyValueStore:
    """Return a Redis store when ``redis_url`` is set, else an in-memory one."""
    if redis_url:
        import redis.asyncio as aioredis  # imported lazily so redis is optional

        return RedisStore(aioredis.from_url(redis_url))
    return InMemoryStore()


# --- High-level idempotency operations ------------------------------------- #


class IdempotencyManager:
    """Binds a store + namespace so services call terse ``begin/complete/release``."""

    def __init__(self, store: KeyValueStore, namespace: str) -> None:
        self._store = store
        self._ns = namespace

    def _key(self, endpoint: str, key: str) -> str:
        return f"{self._ns}:idem:{endpoint}:{key}"

    async def begin(self, key: str, endpoint: str, payload: dict) -> CachedResponse | None:
        full = self._key(endpoint, key)
        request_hash = hash_payload(payload)

        existing = await self._store.get(full)
        if existing is not None:
            return self._interpret(existing, request_hash)

        reserved = await self._store.set_if_absent(
            full,
            json.dumps({"state": "pending", "request_hash": request_hash}),
            ttl=RESERVE_TTL_SECONDS,
        )
        if reserved:
            return None  # caller may proceed

        # Lost the race to another concurrent request: re-read and interpret.
        existing = await self._store.get(full)
        if existing is None:
            return None
        return self._interpret(existing, request_hash)

    @staticmethod
    def _interpret(raw: str, request_hash: str) -> CachedResponse | None:
        record = json.loads(raw)
        if record.get("request_hash") != request_hash:
            raise conflict("Idempotency-Key", "Key was already used with a different request payload")
        if record.get("state") == "completed":
            return CachedResponse(status=record["status"], body=record["body"])
        # Reserved but not yet completed -> a duplicate is in flight.
        raise conflict("Idempotency-Key", "A request with this key is already in progress")

    async def complete(self, key: str, endpoint: str, payload: dict, status: int, body: dict) -> None:
        full = self._key(endpoint, key)
        await self._store.set(
            full,
            json.dumps(
                {
                    "state": "completed",
                    "request_hash": hash_payload(payload),
                    "status": status,
                    "body": body,
                }
            ),
            ttl=RESULT_TTL_SECONDS,
        )

    async def release(self, key: str, endpoint: str) -> None:
        """Drop a reservation after a failed attempt so it can be retried."""
        await self._store.delete(self._key(endpoint, key))
