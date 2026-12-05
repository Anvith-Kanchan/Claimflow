from datetime import date, timedelta

from app.settlement_audit import SettlementAuditError, build_settlement_audit


def sample_payload(**overrides):
    payload = {
        "garage_invoice": "42500.00",
        "assessed_amount": "36400.00",
        "actual_payout": "28900.00",
        "deductions": [
            {"type": "depreciation", "amount": "5200", "reason": "Depreciation applied to replacement parts", "policy_clause": ""},
            {"type": "compulsory_deductible", "amount": "1000", "reason": "Compulsory deductible", "policy_clause": ""},
            {"type": "consumables", "amount": "1300", "reason": "Consumables not admitted", "policy_clause": ""},
        ],
        "policy_add_ons": ["zero_depreciation"],
    }
    payload.update(overrides)
    return payload


def test_audit_reconciles_amounts_and_flags_zero_dep_deduction():
    result = build_settlement_audit(sample_payload())
    assert result["totals"]["assessment_gap"] == "6100.00"
    assert result["totals"]["itemised_deductions"] == "7500.00"
    assert result["totals"]["calculated_payout"] == "28900.00"
    assert result["totals"]["unexplained_difference"] == "0.00"
    codes = {flag["code"] for flag in result["flags"]}
    assert "assessment_gap" in codes
    assert "zero_dep_deduction_review" in codes
    assert "missing_clause_reference" in codes


def test_audit_flags_unexplained_payout_gap():
    result = build_settlement_audit(sample_payload(actual_payout="27000"))
    assert result["totals"]["unexplained_difference"] == "1900.00"
    assert "unreconciled_payout" in {flag["code"] for flag in result["flags"]}
    assert any("₹1900.00" in question for question in result["questions_to_ask"])


def test_audit_does_not_flag_zero_dep_without_depreciation_deduction():
    result = build_settlement_audit(sample_payload(deductions=[
        {"type": "compulsory_deductible", "amount": "1000", "reason": "Deductible", "policy_clause": "Section I"}
    ]))
    assert "zero_dep_deduction_review" not in {flag["code"] for flag in result["flags"]}


def test_negative_amount_is_rejected():
    try:
        build_settlement_audit(sample_payload(actual_payout="-1"))
    except SettlementAuditError as exc:
        assert "actual_payout" in str(exc)
    else:
        raise AssertionError("Expected SettlementAuditError")


def test_deductions_exceeding_assessment_are_flagged_not_rejected():
    result = build_settlement_audit(sample_payload(
        actual_payout="0",
        deductions=[
            {"type": "other", "amount": "40000", "reason": "Other", "policy_clause": "Clause 1"}
        ],
    ))
    assert result["totals"]["calculated_payout"] == "0.00"
    assert result["totals"]["excess_deductions"] == "3600.00"
    codes = {flag["code"] for flag in result["flags"]}
    assert "deductions_exceed_assessment" in codes
    assert "zero_payout_review" in codes


def test_zero_payout_prompts_for_written_decision_and_survey_report():
    result = build_settlement_audit(sample_payload(actual_payout="0", deductions=[]))
    codes = {flag["code"] for flag in result["flags"]}
    assert "zero_payout_review" in codes
    assert any("formal written repudiation letter" in question for question in result["questions_to_ask"])
    assert any("surveyor/loss assessor report" in question for question in result["questions_to_ask"])


def test_engine_protect_addon_prompts_about_reduced_engine_repair_lines():
    result = build_settlement_audit(sample_payload(policy_add_ons=["engine_protect"]))
    codes = {flag["code"] for flag in result["flags"]}
    assert "engine_protect_assessment_review" in codes
    assert any("hydrostatic-lock" in question for question in result["questions_to_ask"])


def test_specialised_motor_deduction_categories_generate_targeted_questions():
    types = ["salvage", "gst_tax_adjustment", "idv_pro_rata", "labour_painting_rate_cap"]
    deductions = [
        {"type": kind, "amount": "100", "reason": "Adjustment shown", "policy_clause": ""}
        for kind in types
    ]
    result = build_settlement_audit(sample_payload(deductions=deductions))
    codes = {flag["code"] for flag in result["flags"]}
    assert {f"{kind}_review" for kind in types}.issubset(codes)
    assert any("salvage" in question.lower() for question in result["questions_to_ask"])
    assert any("GST" in question for question in result["questions_to_ask"])


def test_audit_flags_when_parent_claim_is_not_marked_settled():
    result = build_settlement_audit(sample_payload(), claim_context={
        "claim_amount": "42500.00",
        "coverage_amount": "500000.00",
        "claim_status": "under_review",
    })
    assert "claim_not_marked_settled" in {flag["code"] for flag in result["flags"]}
    assert any("provisional or the final settlement" in question for question in result["questions_to_ask"])


def test_audit_checks_parent_claim_amount_and_recorded_policy_limit():
    result = build_settlement_audit(sample_payload(), claim_context={
        "claim_amount": "40000.00",
        "coverage_amount": "42000.00",
        "claim_status": "under_review",
    })
    codes = {flag["code"] for flag in result["flags"]}
    assert "invoice_differs_from_claim_amount" in codes
    assert "invoice_above_recorded_policy_limit" in codes


def test_customer_can_audit_own_claim_but_not_another_customers_claim(client, customer_headers, other_headers):
    payload = {
        "policy_number": "POL-TEST-001",
        "incident_date": (date.today() - timedelta(days=2)).isoformat(),
        "claim_amount": 12500,
        "description": "A damaged side mirror needs replacement after an incident.",
    }
    created = client.post("/api/claims", json=payload, headers=customer_headers)
    claim_id = created.json["item"]["id"]
    own = client.post(f"/api/claims/{claim_id}/settlement-audit", json=sample_payload(), headers=customer_headers)
    other = client.post(f"/api/claims/{claim_id}/settlement-audit", json=sample_payload(), headers=other_headers)
    assert own.status_code == 200
    assert own.json["claim_number"] == created.json["item"]["claim_number"]
    assert other.status_code == 404


def test_settlement_audit_requires_authentication(client):
    response = client.post("/api/claims/1/settlement-audit", json=sample_payload())
    assert response.status_code == 401
