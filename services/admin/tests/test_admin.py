from __future__ import annotations

from tests.conftest import admin_auth, customer_auth, finance_auth, fraud_auth


# --- reconciliation runs --------------------------------------------------- #


def test_runs_success(client):
    r = client.get("/admin/reconciliation/runs", headers=admin_auth())
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == 2
    assert data["page"] == 1


def test_runs_finance_role(client):
    r = client.get("/admin/reconciliation/runs", headers=finance_auth())
    assert r.status_code == 200


def test_runs_forbidden_for_customer(client):
    r = client.get("/admin/reconciliation/runs", headers=customer_auth())
    assert r.status_code == 403


def test_runs_filter_status(client):
    r = client.get("/admin/reconciliation/runs?status=OK", headers=admin_auth())
    assert r.status_code == 200
    assert r.json()["total"] == 1


def test_runs_invalid_status(client):
    r = client.get("/admin/reconciliation/runs?status=NONSENSE", headers=admin_auth())
    assert r.status_code == 400


# --- disputes -------------------------------------------------------------- #


def test_dispute_success(client):
    r = client.get("/admin/disputes/dp_7b12e304", headers=finance_auth())
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "NEEDS_RESPONSE"
    assert data["amount"] == 4999


def test_dispute_not_found(client):
    r = client.get("/admin/disputes/dp_missing", headers=admin_auth())
    assert r.status_code == 404
    assert r.json()["errors"][0]["details"][0]["attributeName"] == "dispute_id"


def test_dispute_forbidden(client):
    r = client.get("/admin/disputes/dp_7b12e304", headers=customer_auth())
    assert r.status_code == 403


# --- flagged payments ------------------------------------------------------ #


def test_flagged_success(client):
    r = client.get("/admin/payments/flagged", headers=fraud_auth())
    assert r.status_code == 200
    assert r.json()["total"] == 2


def test_flagged_filter_reason(client):
    r = client.get("/admin/payments/flagged?reason=STRIPE_RADAR_FLAGGED", headers=admin_auth())
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1
    assert data["flagged_payments"][0]["reason"] == "STRIPE_RADAR_FLAGGED"


def test_flagged_invalid_reason(client):
    r = client.get("/admin/payments/flagged?reason=BOGUS", headers=admin_auth())
    assert r.status_code == 400


def test_flagged_forbidden_for_finance(client):
    # flagged queue requires admin or fraud-ops; finance-ops is not enough.
    r = client.get("/admin/payments/flagged", headers=finance_auth())
    assert r.status_code == 403
