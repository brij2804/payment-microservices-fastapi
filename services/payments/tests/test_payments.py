from __future__ import annotations

from tests.conftest import CUSTOMER_A, CUSTOMER_B, auth, cs_auth, idem, service_auth


def _body(order_id="ord_payable", pm="pm_ok", amount=4999, currency="USD"):
    return {"order_id": order_id, "payment_method_id": pm, "amount": amount, "currency": currency}


def test_create_payment_success(client):
    r = client.post("/payments", json=_body(), headers={**auth(), **idem()})
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["order_id"] == "ord_payable"
    assert data["status"] == "PENDING"
    assert data["amount"] == 4999
    assert "Correlation-ID" in r.headers


def test_create_payment_requires_bearer(client):
    r = client.post("/payments", json=_body(), headers=idem())
    assert r.status_code == 401
    assert r.json()["errors"][0]["code"].startswith("401.")


def test_create_payment_missing_idempotency_key(client):
    r = client.post("/payments", json=_body(), headers=auth())
    assert r.status_code == 400
    assert r.json()["errors"][0]["details"][0]["attributeName"] == "Idempotency-Key"


def test_create_payment_validation_error(client):
    r = client.post("/payments", json=_body(amount=-5), headers={**auth(), **idem()})
    assert r.status_code == 400
    assert r.json()["errors"][0]["code"] == "400.PAY.1000"


def test_create_payment_order_not_found(client):
    r = client.post("/payments", json=_body(order_id="ord_nope"), headers={**auth(), **idem()})
    assert r.status_code == 404
    assert r.json()["errors"][0]["code"] == "404.PAY.1000"


def test_create_payment_order_not_payable(client):
    r = client.post("/payments", json=_body(order_id="ord_paid", amount=1000), headers={**auth(), **idem()})
    assert r.status_code == 422
    assert r.json()["errors"][0]["details"][0]["attributeName"] == "order.status"


def test_create_payment_card_declined(client):
    r = client.post("/payments", json=_body(pm="pm_decline"), headers={**auth(), **idem()})
    assert r.status_code == 402
    assert r.json()["errors"][0]["code"] == "402.PAY.1000"


def test_create_payment_requires_action_returns_client_secret(client):
    r = client.post("/payments", json=_body(pm="pm_3ds"), headers={**auth(), **idem()})
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "REQUIRES_ACTION"
    assert data["client_secret"]


def test_idempotent_replay_same_payload(client):
    headers = {**auth(), **idem()}
    r1 = client.post("/payments", json=_body(), headers=headers)
    r2 = client.post("/payments", json=_body(), headers=headers)
    assert r1.status_code == r2.status_code == 201
    assert r1.json()["payment_id"] == r2.json()["payment_id"]


def test_idempotent_conflict_different_payload(client):
    headers = {**auth(), **idem()}
    client.post("/payments", json=_body(), headers=headers)
    r = client.post("/payments", json=_body(amount=1), headers=headers)
    assert r.status_code == 409
    assert r.json()["errors"][0]["code"] == "409.PAY.1000"


def test_get_payment_success_owner(client):
    r = client.get("/payments/pay_success", headers=auth())
    assert r.status_code == 200
    data = r.json()
    assert data["payment_method_summary"] == {"brand": "visa", "last4": "4242"}


def test_get_payment_forbidden_other_customer(client):
    r = client.get("/payments/pay_success", headers=auth(subject=CUSTOMER_B))
    assert r.status_code == 403


def test_get_payment_service_role_allowed(client):
    r = client.get("/payments/pay_success", headers=service_auth())
    assert r.status_code == 200


def test_get_payment_not_found(client):
    r = client.get("/payments/pay_missing", headers=auth())
    assert r.status_code == 404


def test_not_acceptable(client):
    r = client.get("/payments/pay_success", headers={**auth(), "Accept": "application/xml"})
    assert r.status_code == 406
    assert r.json()["errors"][0]["code"] == "406.PAY.1000"
