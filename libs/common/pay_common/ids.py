"""Prefixed resource-id generation, matching the id styles in the specs.

Examples from the specs: ``pay_5f2c9a1b``, ``cus_9a3f11b2``, ``ord_8f3a1c2e``,
``re_8a2f91c3``, ``off_3c81a920``, ``dp_7b12e304``, ``evt_1P9k2LJZ9xR3``.
"""
from __future__ import annotations

import secrets


def new_id(prefix: str, nbytes: int = 4) -> str:
    """Return a new ``<prefix>_<hex>`` identifier."""
    return f"{prefix}_{secrets.token_hex(nbytes)}"


def payment_id() -> str:
    return new_id("pay")


def refund_id() -> str:
    return new_id("re")


def customer_id() -> str:
    return new_id("cus")


def order_id() -> str:
    return new_id("ord")


def offer_id() -> str:
    return new_id("off")


def dispute_id() -> str:
    return new_id("dp")


def event_id() -> str:
    return new_id("evt", 6)


def correlation_id() -> str:
    return new_id("corr", 8)
