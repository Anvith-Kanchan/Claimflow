from datetime import date, timedelta


def create_claim(client, headers):
    return client.post("/api/claims", json={
        "policy_number": "POL-TEST-001",
        "incident_date": (date.today() - timedelta(days=3)).isoformat(),
        "claim_amount": 25000,
        "description": "The front headlamp assembly was damaged in a road incident.",
    }, headers=headers).json["item"]


def test_admin_can_move_claim_through_valid_workflow(client, customer_headers, admin_headers):
    claim = create_claim(client, customer_headers)
    claim_id = claim["id"]

    review = client.patch(f"/api/claims/{claim_id}/status", json={"status": "under_review"}, headers=admin_headers)
    assert review.status_code == 200
    assert review.json["item"]["status"] == "under_review"

    approval = client.patch(f"/api/claims/{claim_id}/status", json={"status": "approved"}, headers=admin_headers)
    assert approval.status_code == 200
    assert approval.json["item"]["status"] == "approved"

    settlement_review = {
        "garage_invoice": "25000.00",
        "assessed_amount": "25000.00",
        "actual_payout": "25000.00",
        "deductions": [],
        "policy_add_ons": [],
    }
    settlement = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "settled", "settlement_review": settlement_review},
        headers=admin_headers,
    )
    assert settlement.status_code == 200
    assert settlement.json["item"]["status"] == "settled"


def test_invalid_transition_is_rejected(client, customer_headers, admin_headers):
    claim = create_claim(client, customer_headers)
    response = client.patch(
        f"/api/claims/{claim['id']}/status", json={"status": "settled"}, headers=admin_headers
    )
    assert response.status_code == 409
    assert response.json["error"]["code"] == "invalid_transition"


def test_rejection_requires_a_reason(client, customer_headers, admin_headers):
    claim = create_claim(client, customer_headers)
    client.patch(f"/api/claims/{claim['id']}/status", json={"status": "under_review"}, headers=admin_headers)
    response = client.patch(
        f"/api/claims/{claim['id']}/status", json={"status": "rejected", "note": "No"}, headers=admin_headers
    )
    assert response.status_code == 400


def test_rejection_reason_is_recorded_in_history(client, customer_headers, admin_headers):
    claim = create_claim(client, customer_headers)
    claim_id = claim["id"]
    client.patch(f"/api/claims/{claim_id}/status", json={"status": "under_review"}, headers=admin_headers)
    client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "rejected", "note": "Required supporting documents were missing."},
        headers=admin_headers,
    )
    history = client.get(f"/api/claims/{claim_id}/history", headers=customer_headers)
    assert history.status_code == 200
    assert history.json["items"][-1]["to_status"] == "rejected"
    assert history.json["items"][-1]["note"] == "Required supporting documents were missing."
