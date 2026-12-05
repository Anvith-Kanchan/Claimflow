from decimal import Decimal

from hypothesis import given, settings, strategies as st

from app.settlement_audit import build_settlement_audit


amounts = st.integers(min_value=0, max_value=10_000_000).map(lambda value: str(value) + ".00")


@given(assessment=st.integers(min_value=0, max_value=100_000), deduction=st.integers(min_value=0, max_value=100_000))
@settings(max_examples=150, deadline=None)
def test_calculated_payout_is_never_negative_and_never_exceeds_assessment(assessment, deduction):
    result = build_settlement_audit({
        "garage_invoice": str(max(assessment, 1)),
        "assessed_amount": str(assessment),
        "actual_payout": "0",
        "deductions": [{"type": "other", "amount": str(deduction), "reason": "test", "policy_clause": "Clause 1"}],
        "policy_add_ons": [],
    })
    calculated = Decimal(result["totals"]["calculated_payout"])
    assert Decimal("0") <= calculated <= Decimal(assessment)


@given(assessment=st.integers(min_value=1, max_value=100_000), deductions=st.lists(st.integers(min_value=0, max_value=10_000), max_size=8))
@settings(max_examples=150, deadline=None)
def test_more_deductions_cannot_increase_calculated_payout(assessment, deductions):
    def calculate(values):
        return Decimal(build_settlement_audit({
            "garage_invoice": str(assessment),
            "assessed_amount": str(assessment),
            "actual_payout": "0",
            "deductions": [{"type": "other", "amount": str(value), "reason": "test", "policy_clause": "Clause 1"} for value in values],
            "policy_add_ons": [],
        })["totals"]["calculated_payout"])
    baseline = calculate(deductions)
    increased = calculate(deductions + [1])
    assert increased <= baseline


@given(values=st.lists(st.integers(min_value=0, max_value=100_000), max_size=10))
@settings(max_examples=100, deadline=None)
def test_deduction_order_does_not_change_total(values):
    def calculate(items):
        result = build_settlement_audit({
            "garage_invoice": "1000000",
            "assessed_amount": "1000000",
            "actual_payout": "0",
            "deductions": [{"type": "other", "amount": str(value), "reason": "test", "policy_clause": ""} for value in items],
            "policy_add_ons": [],
        })
        return result["totals"]["itemised_deductions"]
    assert calculate(values) == calculate(list(reversed(values)))
