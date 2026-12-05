from datetime import date, timedelta

from app.models import Claim, Policy, SettlementAuditRecord, User


def create_claim(client, headers):
    response = client.post(
        "/api/claims",
        json={
            "policy_number": "POL-TEST-001",
            "incident_date": (date.today() - timedelta(days=2)).isoformat(),
            "claim_amount": 12500,
            "description": "The rear bumper was damaged in a parking incident.",
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json["item"]["id"]


def audit_payload():
    return {
        "garage_invoice": "12500",
        "assessed_amount": "12000",
        "actual_payout": "11000",
        "deductions": [{
            "type": "compulsory_deductible",
            "amount": "1000",
            "reason": "Compulsory deductible shown in settlement",
            "policy_clause": "Clause 1",
        }],
        "policy_add_ons": [],
        "motor_rule_checks": {
            "policy_uses_common_part_depreciation_schedule": False,
            "part_replacements": [],
            "ctl": {"policy_uses_75_percent_test": False},
            "return_to_invoice_addon": False,
        },
    }


def test_saved_settlement_audit_can_be_listed_and_deleted_by_its_author(client, customer_headers):
    claim_id = create_claim(client, customer_headers)
    saved = client.post(
        f"/api/claims/{claim_id}/settlement-audits",
        json=audit_payload(),
        headers=customer_headers,
    )

    assert saved.status_code == 201
    record_id = saved.json["item"]["id"]
    assert saved.json["item"]["input"]["garage_invoice"] == "12500.00"
    assert "source_document" not in saved.json["item"]["input"]

    history = client.get(f"/api/claims/{claim_id}/settlement-audits", headers=customer_headers)
    assert history.status_code == 200
    assert [record["id"] for record in history.json["items"]] == [record_id]
    assert history.json["items"][0]["result"]["totals"]["actual_payout"] == "11000.00"

    deleted = client.delete(
        f"/api/claims/{claim_id}/settlement-audits/{record_id}",
        headers=customer_headers,
    )
    assert deleted.status_code == 200
    assert deleted.json["deleted"] is True

    history_after_delete = client.get(f"/api/claims/{claim_id}/settlement-audits", headers=customer_headers)
    assert history_after_delete.status_code == 200
    assert history_after_delete.json["items"] == []


def test_saved_settlement_audit_is_not_visible_to_another_customer(client, customer_headers, other_headers):
    claim_id = create_claim(client, customer_headers)
    saved = client.post(
        f"/api/claims/{claim_id}/settlement-audits",
        json=audit_payload(),
        headers=customer_headers,
    )
    audit_id = saved.json["item"]["id"]

    listing = client.get(f"/api/claims/{claim_id}/settlement-audits", headers=other_headers)
    deletion = client.delete(
        f"/api/claims/{claim_id}/settlement-audits/{audit_id}",
        headers=other_headers,
    )

    assert listing.status_code == 404
    assert deletion.status_code == 404


def test_saved_audit_endpoint_rejects_invalid_limit(client, customer_headers):
    claim_id = create_claim(client, customer_headers)
    response = client.get(
        f"/api/claims/{claim_id}/settlement-audits?limit=500",
        headers=customer_headers,
    )
    assert response.status_code == 400
