from __future__ import annotations

import json

from app.config import settings
from app.services.stripe_gateway import StripeGateway
from tests.conftest import admin_auth, auth, cs_auth, idem


def test_refund_success_202(client):
    r = client.post("/payments/pay_success/refund", json={"amount": 400, "reason": "requested_by_customer"},
                    headers={**cs_auth(), **idem()})
    assert r.status_code == 202, r.text
    data = r.json()
    assert data["status"] == "REFUND_PENDING"
    assert data["amount"] == 400


def test_refund_full_when_amount_omitted(client):
    r = client.post("/payments/pay_success/refund", json={}, headers={**admin_auth(), **idem()})
    assert r.status_code == 202
    assert r.json()["amount"] == 1000


def test_refund_forbidden_for_customer(client):
    r = client.post("/payments/pay_success/refund", json={"amount": 100},
                    headers={**auth(), **idem()})
    assert r.status_code == 403


def test_refund_exceeds_balance(client):
    r = client.post("/payments/pay_success/refund", json={"amount": 99999},
                    headers={**cs_auth(), **idem()})
    assert r.status_code == 400
    assert r.json()["errors"][0]["details"][0]["attributeName"] == "amount"


def test_refund_payment_not_found(client):
    r = client.post("/payments/pay_missing/refund", json={}, headers={**cs_auth(), **idem()})
    assert r.status_code == 404


def _signed(client, event: dict):
    gw = StripeGateway(settings.stripe_webhook_secret)
    raw = json.dumps(event).encode()
    return client.post("/webhooks/stripe", content=raw,
                       headers={"Stripe-Signature": gw.sign(raw), "Content-Type": "application/json"})


def test_webhook_invalid_signature(client):
    r = client.post("/webhooks/stripe", content=b'{"id":"evt_1","type":"x"}',
                    headers={"Stripe-Signature": "bad", "Content-Type": "application/json"})
    assert r.status_code == 401
    assert r.json()["errors"][0]["code"] == "401.PAY.1003"


def test_webhook_malformed_json(client):
    gw = StripeGateway(settings.stripe_webhook_secret)
    raw = b"not json"
    r = client.post("/webhooks/stripe", content=raw,
                    headers={"Stripe-Signature": gw.sign(raw), "Content-Type": "application/json"})
    assert r.status_code == 400


def test_webhook_success_updates_payment(client):
    event = {"id": "evt_ok_1", "type": "payment_intent.succeeded",
             "data": {"object": {"id": "pi_success", "status": "succeeded"}}}
    r = _signed(client, event)
    assert r.status_code == 200
    assert r.json() == {"received": True}
    # Duplicate delivery is an idempotent no-op (still 200).
    r2 = _signed(client, event)
    assert r2.status_code == 200
