"""Pluggable Stripe gateway (async, with resilience).

This is a *stub* that emulates the parts of Stripe the payments service needs:
authorizing/capturing a PaymentIntent, issuing a refund, and verifying webhook
signatures. It is deterministic and requires no network or API keys, so the
service is fully runnable out of the box.

Because the provider is an external dependency, every call goes through
:func:`call_with_resilience` (timeout + bounded retries + a shared circuit
breaker). A transient provider outage is retried and, if it persists, surfaces
to the caller as ``503.GATEWAY.1000``; a hard card decline is a domain outcome
(``402``), not a transport failure, so it is returned normally.

The payment_method_id suffix drives the outcome so every branch is testable:

* ``..._decline``      -> declined (domain 402)
* ``..._3ds``          -> requires 3-D Secure (client_secret returned)
* ``..._unavailable``  -> provider outage (transient -> retried -> 503)
* ``..._timeout``      -> provider timeout (transient -> retried -> 503)
* anything else        -> succeeds provisionally as PENDING

To go live, replace the ``_do_*`` methods with real ``stripe`` SDK calls; the
resilience wrapper and the router code stay unchanged.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
from dataclasses import dataclass

from pay_common.ids import new_id
from pay_common.resilience import (
    CircuitBreaker,
    UpstreamUnavailable,
    call_with_resilience,
)


@dataclass
class ChargeResult:
    provider_payment_intent_id: str
    status: str  # one of: succeeded, requires_action, failed, pending
    card_brand: str
    card_last4: str
    client_secret: str | None = None
    decline_reason: str | None = None


class StripeGateway:
    def __init__(
        self,
        webhook_secret: str,
        *,
        breaker: CircuitBreaker | None = None,
        timeout: float = 5.0,
        retries: int = 2,
    ) -> None:
        self._webhook_secret = webhook_secret
        self._timeout = timeout
        self._retries = retries
        self._breaker = breaker or CircuitBreaker("stripe", failure_threshold=5, reset_timeout=30.0)

    @property
    def breaker(self) -> CircuitBreaker:
        return self._breaker

    # --- Charging ---------------------------------------------------------- #

    async def create_and_confirm_intent(
        self, *, amount: int, currency: str, payment_method_id: str
    ) -> ChargeResult:
        return await call_with_resilience(
            self._do_intent,
            amount=amount,
            currency=currency,
            payment_method_id=payment_method_id,
            breaker=self._breaker,
            retries=self._retries,
            timeout=self._timeout,
            label="stripe.create_and_confirm_intent",
        )

    async def _do_intent(self, *, amount: int, currency: str, payment_method_id: str) -> ChargeResult:
        self._maybe_fail(payment_method_id)
        intent_id = new_id("pi", 8)
        brand, last4 = _fake_card(payment_method_id)
        if payment_method_id.endswith("_decline"):
            return ChargeResult(intent_id, "failed", brand, last4, decline_reason="card_declined")
        if payment_method_id.endswith("_3ds"):
            return ChargeResult(
                intent_id, "requires_action", brand, last4, client_secret=new_id("pi_secret", 12)
            )
        # Provisional success: authoritative confirmation arrives via webhook.
        return ChargeResult(intent_id, "pending", brand, last4)

    async def create_refund(self, *, provider_payment_intent_id: str, amount: int) -> str:
        return await call_with_resilience(
            self._do_refund,
            provider_payment_intent_id=provider_payment_intent_id,
            amount=amount,
            breaker=self._breaker,
            retries=self._retries,
            timeout=self._timeout,
            label="stripe.create_refund",
        )

    async def _do_refund(self, *, provider_payment_intent_id: str, amount: int) -> str:
        self._maybe_fail(provider_payment_intent_id)
        return new_id("re", 8)

    @staticmethod
    def _maybe_fail(token: str) -> None:
        """Simulate transient provider failures for testability."""
        if token.endswith("_unavailable"):
            raise UpstreamUnavailable("stripe: provider temporarily unavailable")
        if token.endswith("_timeout"):
            raise asyncio.TimeoutError()

    # --- Webhook signature verification ------------------------------------ #

    def sign(self, payload: bytes) -> str:
        """Produce a signature the way our stub Stripe would (for tests/seed)."""
        return hmac.new(self._webhook_secret.encode(), payload, hashlib.sha256).hexdigest()

    def verify_signature(self, payload: bytes, signature_header: str | None) -> bool:
        if not signature_header:
            return False
        provided = signature_header
        if "v1=" in signature_header:
            parts = dict(p.split("=", 1) for p in signature_header.split(",") if "=" in p)
            provided = parts.get("v1", "")
        expected = self.sign(payload)
        return hmac.compare_digest(expected, provided)


def _fake_card(payment_method_id: str) -> tuple[str, str]:
    digest = hashlib.sha256(payment_method_id.encode()).hexdigest()
    brands = ["visa", "mastercard", "amex", "discover"]
    brand = brands[int(digest[:2], 16) % len(brands)]
    last4 = str(int(digest[2:6], 16) % 10000).zfill(4)
    return brand, last4
