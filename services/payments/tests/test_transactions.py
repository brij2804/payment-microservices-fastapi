from __future__ import annotations

from tests.conftest import CUSTOMER_A, CUSTOMER_B, auth, service_auth


def test_list_transactions_success(client):
    r = client.get(f"/customers/{CUSTOMER_A}/transactions", headers=auth(CUSTOMER_A))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["page"] == 1 and data["page_size"] == 20
    assert data["total"] >= 1
    assert any(t["payment_id"] == "pay_success" for t in data["transactions"])


def test_list_transactions_forbidden(client):
    r = client.get(f"/customers/{CUSTOMER_A}/transactions", headers=auth(CUSTOMER_B))
    assert r.status_code == 403


def test_list_transactions_service_role(client):
    r = client.get(f"/customers/{CUSTOMER_A}/transactions", headers=service_auth())
    assert r.status_code == 200


def test_list_transactions_customer_not_found(client):
    r = client.get("/customers/cus_missing/transactions", headers=service_auth())
    assert r.status_code == 404


def test_pagination_bounds(client):
    r = client.get(f"/customers/{CUSTOMER_A}/transactions?page_size=500", headers=auth(CUSTOMER_A))
    assert r.status_code == 400  # exceeds max page_size (100)
