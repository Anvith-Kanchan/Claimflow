from datetime import date, timedelta


def _claim(client, headers):
    response = client.post("/api/claims", json={
        "policy_number": "POL-TEST-001",
        "incident_date": (date.today() - timedelta(days=1)).isoformat(),
        "claim_amount": 10000,
        "description": "Fictional front bumper damage for test.",
    }, headers=headers)
    assert response.status_code == 201
    return response.json["item"]["id"]


def test_document_completeness_endpoint_is_claim_scoped(client, customer_headers, other_headers):
    claim_id = _claim(client, customer_headers)
    payload = {"documents": [{"type": "garage_invoice", "provided": True}]}
    assert client.post(f"/api/claims/{claim_id}/document-completeness", json=payload, headers=customer_headers).status_code == 200
    assert client.post(f"/api/claims/{claim_id}/document-completeness", json=payload, headers=other_headers).status_code == 404


def test_line_item_comparison_endpoint(client, customer_headers):
    claim_id = _claim(client, customer_headers)
    response = client.post(f"/api/claims/{claim_id}/line-item-comparison", json={
        "invoice_lines": [{"description": "Front bumper replacement", "amount": "10000"}],
        "assessment_lines": [{"description": "Front bumper repair", "amount": "6000"}],
    }, headers=customer_headers)
    assert response.status_code == 200
    assert response.json["item"]["matches"]


def test_escalation_dossier_endpoint_recomputes_audit(client, customer_headers):
    claim_id = _claim(client, customer_headers)
    response = client.post(f"/api/claims/{claim_id}/escalation-dossier", json={
        "settlement": {
            "garage_invoice": "10000",
            "assessed_amount": "8000",
            "actual_payout": "7000",
            "deductions": [{"type": "other", "amount": "500", "reason": "Adjustment", "policy_clause": ""}],
            "policy_add_ons": [],
        },
        "evidence_refs": [{"label": "Invoice", "source_name": "invoice.pdf", "page": 1}],
    }, headers=customer_headers)
    assert response.status_code == 200
    assert "invoice.pdf, page 1" in response.json["item"]["body"]
    assert response.json["item"]["is_draft_only"] is True
