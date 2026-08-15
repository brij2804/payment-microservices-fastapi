"""Datetime helpers so every service serializes timestamps identically.

The specs render timestamps as UTC in ``...Z`` form, e.g.
``2026-08-11T10:15:30Z``. :data:`IsoDatetime` is a Pydantic-annotated
``datetime`` that serializes to exactly that.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import PlainSerializer


def iso_z(dt: datetime) -> str:
    """Format a datetime as ``YYYY-MM-DDTHH:MM:SSZ`` (UTC, no microseconds)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc).replace(microsecond=0)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


IsoDatetime = Annotated[datetime, PlainSerializer(iso_z, return_type=str)]
