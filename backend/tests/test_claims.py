from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


def valid_claim(**overrides):
    payload = {
        "policy_number": "POL-TEST-001",
        "incident_date": (date.today() - timedelta(days=2)).isoformat(),
        "claim_amount": 12500,
        "description": "A damaged side mirror needs replacement after an incident.",
    }
    payload.update(overrides)
    return payload


def test_customer_can_submit_claim_and_history_is_created(client, customer_headers):
    response = client.post("/api/claims", json=valid_claim(), headers=customer_headers)
    assert response.status_code == 201
    claim_id = response.json["item"]["id"]
    assert response.json["item"]["status"] == "submitted"

    history = client.get(f"/api/claims/{claim_id}/history", headers=customer_headers)
    assert history.status_code == 200
    assert [event["to_status"] for event in history.json["items"]] == ["submitted"]


def test_negative_amount_is_rejected(client, customer_headers):
    response = client.post("/api/claims", json=valid_claim(claim_amount=-10), headers=customer_headers)
    assert response.status_code == 400


def test_claim_cannot_exceed_policy_coverage(client, customer_headers):
    response = client.post("/api/claims", json=valid_claim(claim_amount=500001), headers=customer_headers)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "coverage_exceeded"


def test_future_incident_date_is_rejected(client, customer_headers):
    app_today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    future = (app_today + timedelta(days=1)).isoformat()
    response = client.post("/api/claims", json=valid_claim(incident_date=future), headers=customer_headers)
    assert response.status_code == 400


def test_customer_cannot_submit_against_someone_elses_policy(client, customer_headers):
    response = client.post("/api/claims", json=valid_claim(policy_number="POL-OTHER-001"), headers=customer_headers)
    assert response.status_code == 404


def test_idempotent_retry_returns_existing_claim(client, customer_headers):
    headers = {**customer_headers, "Idempotency-Key": "retry-key-001"}
    first = client.post("/api/claims", json=valid_claim(), headers=headers)
    second = client.post("/api/claims", json=valid_claim(), headers=headers)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json["replayed"] is True
    assert first.json["item"]["id"] == second.json["item"]["id"]


def test_idempotency_key_cannot_be_reused_for_different_payload(client, customer_headers):
    headers = {**customer_headers, "Idempotency-Key": "retry-key-002"}
    client.post("/api/claims", json=valid_claim(), headers=headers)
    changed = client.post("/api/claims", json=valid_claim(claim_amount=13000), headers=headers)
    assert changed.status_code == 409
    assert changed.json["error"]["code"] == "idempotency_conflict"


def test_customer_cannot_read_another_customers_claim(client, customer_headers, other_headers):
    created = client.post("/api/claims", json=valid_claim(), headers=customer_headers)
    claim_id = created.json["item"]["id"]
    response = client.get(f"/api/claims/{claim_id}", headers=other_headers)
    assert response.status_code == 404


def test_customer_cannot_change_claim_status(client, customer_headers):
    created = client.post("/api/claims", json=valid_claim(), headers=customer_headers)
    claim_id = created.json["item"]["id"]
    response = client.patch(
        f"/api/claims/{claim_id}/status", json={"status": "approved"}, headers=customer_headers
    )
    assert response.status_code == 403
