import pytest

from app.settlement_audit import SettlementAuditError, build_settlement_audit


def base_payload():
    return {
        "garage_invoice": "150000",
        "assessed_amount": "100000",
        "actual_payout": "50000",
        "deductions": [],
        "policy_add_ons": [],
    }


def part_check(*, confirmed, category="rubber_plastic_tyres_batteries_airbags", depreciation="6000"):
    payload = base_payload()
    payload["motor_rule_checks"] = {
        "policy_uses_common_part_depreciation_schedule": confirmed,
        "part_replacements": [{
            "category": category,
            "part_amount": "10000",
            "depreciation_applied": depreciation,
        }],
        "ctl": {"policy_uses_75_percent_test": False},
        "return_to_invoice_addon": False,
    }
    return payload


def test_common_part_depreciation_reference_flags_only_when_policy_schedule_confirmed():
    result = build_settlement_audit(part_check(confirmed=True))
    codes = {flag["code"] for flag in result["flags"]}

    assert "part_depreciation_above_reference_1" in codes
    assert result["motor_rule_checks"]["part_depreciation"][0]["reference_rate"] == "50.00"


def test_part_depreciation_does_not_assume_policy_schedule():
    result = build_settlement_audit(part_check(confirmed=False))
    codes = {flag["code"] for flag in result["flags"]}

    assert "part_depreciation_schedule_not_confirmed" in codes
    assert not any(code.startswith("part_depreciation_above_reference_") for code in codes)


@pytest.mark.parametrize(
    ("category", "rate", "expected_amount"),
    [
        ("rubber_plastic_tyres_batteries_airbags", "50.00", "5000.00"),
        ("fibreglass", "30.00", "3000.00"),
        ("glass", "0.00", "0.00"),
    ],
)
def test_reference_schedule_uses_correct_category_rate(category, rate, expected_amount):
    payload = part_check(confirmed=True, category=category, depreciation="0")
    result = build_settlement_audit(payload)
    row = result["motor_rule_checks"]["part_depreciation"][0]

    assert row["reference_rate"] == rate
    assert row["part_amount"] == "10000.00"


def test_zero_depreciation_addon_suppresses_base_schedule_comparison():
    payload = part_check(confirmed=True)
    payload["policy_add_ons"] = ["zero_depreciation"]
    result = build_settlement_audit(payload)
    codes = {flag["code"] for flag in result["flags"]}

    assert result["motor_rule_checks"]["part_schedule_active"] is False
    assert "zero_dep_part_schedule_needs_endorsement_review" in codes
    assert not any(code.startswith("part_depreciation_above_reference_") for code in codes)


def test_ctl_75_percent_check_runs_only_when_policy_confirms_it():
    payload = base_payload()
    payload["motor_rule_checks"] = {
        "policy_uses_common_part_depreciation_schedule": False,
        "part_replacements": [],
        "ctl": {
            "policy_uses_75_percent_test": True,
            "idv": "1000000",
            "repair_retrieval_cost_before_tax": "760000",
        },
        "return_to_invoice_addon": False,
    }
    result = build_settlement_audit(payload)
    codes = {flag["code"] for flag in result["flags"]}

    assert "possible_ctl_threshold_exceeded" in codes
    assert result["motor_rule_checks"]["ctl"]["reference_threshold_amount"] == "750000.00"


def test_ctl_at_exactly_75_percent_is_not_reported_as_exceeding_threshold():
    payload = base_payload()
    payload["motor_rule_checks"] = {
        "policy_uses_common_part_depreciation_schedule": False,
        "part_replacements": [],
        "ctl": {
            "policy_uses_75_percent_test": True,
            "idv": "1000000",
            "repair_retrieval_cost_before_tax": "750000",
        },
        "return_to_invoice_addon": False,
    }
    result = build_settlement_audit(payload)
    codes = {flag["code"] for flag in result["flags"]}

    assert "ctl_threshold_not_exceeded" in codes
    assert "possible_ctl_threshold_exceeded" not in codes


def test_ctl_values_without_policy_confirmation_are_rejected():
    payload = base_payload()
    payload["motor_rule_checks"] = {
        "ctl": {
            "policy_uses_75_percent_test": False,
            "idv": "1000000",
            "repair_retrieval_cost_before_tax": "760000",
        },
    }
    with pytest.raises(SettlementAuditError, match="Confirm that your policy uses"):
        build_settlement_audit(payload)


def test_rti_prompts_for_wording_only_after_confirmed_ctl_threshold():
    payload = base_payload()
    payload["policy_add_ons"] = []
    payload["motor_rule_checks"] = {
        "policy_uses_common_part_depreciation_schedule": False,
        "part_replacements": [],
        "ctl": {
            "policy_uses_75_percent_test": True,
            "idv": "1000000",
            "repair_retrieval_cost_before_tax": "760000",
        },
        "return_to_invoice_addon": True,
    }
    result = build_settlement_audit(payload)
    codes = {flag["code"] for flag in result["flags"]}

    assert "return_to_invoice_addon_review" in codes
    assert "RTI" in " ".join(result["questions_to_ask"]) or "Return to Invoice" in " ".join(result["questions_to_ask"])
