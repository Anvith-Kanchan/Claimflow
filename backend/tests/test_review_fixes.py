from datetime import date, datetime as RealDateTime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import Update

import pytest

from app import create_app
from app.extensions import db
from app.models import User
from app import routes


def claim_payload(amount=12500):
    return {
        "policy_number": "POL-TEST-001",
        "incident_date": (date.today() - timedelta(days=2)).isoformat(),
        "claim_amount": amount,
        "description": "A damaged side mirror needs replacement after an incident.",
    }


def test_claim_amount_rounding_to_zero_is_a_validation_error(client, customer_headers):
    response = client.post("/api/claims", json=claim_payload("0.001"), headers=customer_headers)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "validation_error"


def test_incident_date_uses_configured_india_timezone(monkeypatch, client, customer_headers):
    class FixedDateTime:
        @staticmethod
        def now(tz=None):
            utc_time = RealDateTime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
            return utc_time.astimezone(tz)

    monkeypatch.setattr(routes, "datetime", FixedDateTime)
    payload = claim_payload()
    payload["incident_date"] = "2026-12-05"

    response = client.post("/api/claims", json=payload, headers=customer_headers)
    assert response.status_code == 201


def test_role_is_rechecked_against_database_after_token_issuance(app, client, admin_headers, customer_headers):
    created = client.post("/api/claims", json=claim_payload(), headers=customer_headers)
    claim_id = created.json["item"]["id"]

    with app.app_context():
        admin = User.query.filter_by(email="admin@example.test").one()
        admin.role = "customer"
        db.session.commit()

    response = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "under_review"},
        headers=admin_headers,
    )
    assert response.status_code == 403


def test_parent_claim_context_is_used_in_settlement_audit(client, customer_headers):
    created = client.post("/api/claims", json=claim_payload(40000), headers=customer_headers)
    claim_id = created.json["item"]["id"]
    audit = client.post(
        f"/api/claims/{claim_id}/settlement-audit",
        json={
            "garage_invoice": "42500",
            "assessed_amount": "36400",
            "actual_payout": "28900",
            "deductions": [],
            "policy_add_ons": [],
        },
        headers=customer_headers,
    )

    assert audit.status_code == 200
    codes = {flag["code"] for flag in audit.json["item"]["flags"]}
    assert "invoice_differs_from_claim_amount" in codes


def test_production_app_refuses_missing_or_weak_secrets(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="Production startup requires"):
        create_app()


def test_production_app_rejects_compose_demo_secrets(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "local-development-secret-change-me")
    monkeypatch.setenv("JWT_SECRET_KEY", "local-jwt-secret-change-me")

    with pytest.raises(RuntimeError, match="Production startup requires"):
        create_app()


def test_status_transition_is_rejected_after_state_has_changed(client, customer_headers, admin_headers):
    created = client.post("/api/claims", json=claim_payload(), headers=customer_headers)
    claim_id = created.json["item"]["id"]

    first = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "under_review"},
        headers=admin_headers,
    )
    second = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "under_review"},
        headers=admin_headers,
    )
    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json['error']['code'] == 'invalid_transition'



def test_status_update_returns_conflict_if_conditional_update_loses_race(
    client, customer_headers, admin_headers, monkeypatch
):
    created = client.post("/api/claims", json=claim_payload(), headers=customer_headers)
    claim_id = created.json["item"]["id"]
    started = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "under_review"},
        headers=admin_headers,
    )
    assert started.status_code == 200

    original_execute = Session.execute

    def simulate_competing_update(session, statement, *args, **kwargs):
        if isinstance(statement, Update) and statement.table.name == "claims":
            return SimpleNamespace(rowcount=0)
        return original_execute(session, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "execute", simulate_competing_update)
    response = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "approved"},
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json["error"]["code"] == "status_conflict"



def create_approved_claim(client, customer_headers, admin_headers):
    created = client.post("/api/claims", json=claim_payload(), headers=customer_headers)
    claim_id = created.json["item"]["id"]
    under_review = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "under_review"},
        headers=admin_headers,
    )
    assert under_review.status_code == 200
    approved = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "approved"},
        headers=admin_headers,
    )
    assert approved.status_code == 200
    return claim_id


def clean_settlement_review():
    return {
        "garage_invoice": "12500",
        "assessed_amount": "12500",
        "actual_payout": "12500",
        "deductions": [],
        "policy_add_ons": [],
    }


def test_admin_cannot_mark_claim_settled_without_pre_settlement_review(client, customer_headers, admin_headers):
    claim_id = create_approved_claim(client, customer_headers, admin_headers)
    response = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "settled"},
        headers=admin_headers,
    )
    assert response.status_code == 409
    assert response.json["error"]["code"] == "settlement_review_required"


def test_admin_can_settle_after_clean_pre_settlement_review(client, customer_headers, admin_headers):
    claim_id = create_approved_claim(client, customer_headers, admin_headers)
    response = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "settled", "settlement_review": clean_settlement_review()},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json["item"]["status"] == "settled"


def test_admin_must_acknowledge_pre_settlement_review_flags(client, customer_headers, admin_headers):
    claim_id = create_approved_claim(client, customer_headers, admin_headers)
    review = clean_settlement_review()
    review["actual_payout"] = "10000"
    response = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "settled", "settlement_review": review},
        headers=admin_headers,
    )
    assert response.status_code == 409
    assert response.json["error"]["code"] == "settlement_review_acknowledgement_required"
    assert response.json["review_flags"]

    approved = client.patch(
        f"/api/claims/{claim_id}/status",
        json={
            "status": "settled",
            "settlement_review": review,
            "settlement_review_acknowledged": True,
            "note": "Reviewed the payout gap and confirmed the supporting settlement document.",
        },
        headers=admin_headers,
    )
    assert approved.status_code == 200
    assert approved.json["item"]["status"] == "settled"
