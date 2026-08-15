from __future__ import annotations

from tests.conftest import CUSTOMER_A, CUSTOMER_B, auth, idem, service_auth


# --- wallet ---------------------------------------------------------------- #


def test_wallet_success(client):
    r = client.get(f"/customers/{CUSTOMER_A}/wallet", headers=auth(CUSTOMER_A))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["balance"] == 1500
    assert data["currency"] == "USD"


def test_wallet_forbidden(client):
    r = client.get(f"/customers/{CUSTOMER_A}/wallet", headers=auth(CUSTOMER_B))
    assert r.status_code == 403


def test_wallet_service_role(client):
    r = client.get(f"/customers/{CUSTOMER_A}/wallet", headers=service_auth())
    assert r.status_code == 200


def test_wallet_customer_not_found(client):
    r = client.get("/customers/cus_missing/wallet", headers=service_auth())
    assert r.status_code == 404


# --- offers ---------------------------------------------------------------- #


def test_offers_only_active(client):
    r = client.get(f"/customers/{CUSTOMER_A}/offers", headers=auth(CUSTOMER_A))
    assert r.status_code == 200
    offers = r.json()["offers"]
    assert len(offers) == 1
    assert offers[0]["offer_id"] == "off_active"


def test_offers_empty_not_error(client):
    r = client.get(f"/customers/{CUSTOMER_B}/offers", headers=auth(CUSTOMER_B))
    assert r.status_code == 200
    assert r.json()["offers"] == []


# --- points redeem --------------------------------------------------------- #


def test_redeem_to_wallet(client):
    r = client.post(f"/customers/{CUSTOMER_A}/points/redeem", json={"points": 500},
                    headers={**auth(CUSTOMER_A), **idem()})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["points_redeemed"] == 500
    assert data["value_credited"] == 500
    assert data["remaining_points"] == 1200


def test_redeem_insufficient_points(client):
    r = client.post(f"/customers/{CUSTOMER_B}/points/redeem", json={"points": 999},
                    headers={**auth(CUSTOMER_B), **idem()})
    assert r.status_code == 422
    assert r.json()["errors"][0]["details"][0]["attributeName"] == "points"


def test_redeem_invalid_points(client):
    r = client.post(f"/customers/{CUSTOMER_A}/points/redeem", json={"points": 0},
                    headers={**auth(CUSTOMER_A), **idem()})
    assert r.status_code == 400


def test_redeem_forbidden_service_role(client):
    # Redemption requires the customer themselves; a service role is not enough.
    r = client.post(f"/customers/{CUSTOMER_A}/points/redeem", json={"points": 100},
                    headers={**service_auth(), **idem()})
    assert r.status_code == 403


def test_redeem_order_not_found(client):
    r = client.post(f"/customers/{CUSTOMER_A}/points/redeem", json={"points": 100, "order_id": "ord_nope"},
                    headers={**auth(CUSTOMER_A), **idem()})
    assert r.status_code == 404


def test_redeem_idempotent_replay(client):
    headers = {**auth(CUSTOMER_A), **idem()}
    r1 = client.post(f"/customers/{CUSTOMER_A}/points/redeem", json={"points": 100}, headers=headers)
    r2 = client.post(f"/customers/{CUSTOMER_A}/points/redeem", json={"points": 100}, headers=headers)
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()  # cached, points not deducted twice


def test_redeem_missing_idempotency_key(client):
    r = client.post(f"/customers/{CUSTOMER_A}/points/redeem", json={"points": 100},
                    headers=auth(CUSTOMER_A))
    assert r.status_code == 400
