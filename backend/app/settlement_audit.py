"""Deterministic checks for motor-claim settlement transparency.

This module does not determine coverage or predict claim outcomes. It checks
arithmetic and highlights inconsistencies that a policyholder can ask the
insurer to explain against the actual policy wording and survey report.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("999999999999.99")
ALLOWED_DEDUCTIONS = {
    "depreciation",
    "compulsory_deductible",
    "voluntary_deductible",
    "consumables",
    "betterment",
    "salvage",
    "gst_tax_adjustment",
    "idv_pro_rata",
    "labour_painting_rate_cap",
    "other",
}
ALLOWED_ADDONS = {"zero_depreciation", "consumables_cover", "engine_protect"}
DEDUCTION_LABELS = {
    "depreciation": "Depreciation",
    "compulsory_deductible": "Compulsory deductible",
    "voluntary_deductible": "Voluntary deductible",
    "consumables": "Consumables",
    "betterment": "Betterment",
    "salvage": "Salvage value",
    "gst_tax_adjustment": "GST / tax adjustment",
    "idv_pro_rata": "IDV / pro-rata adjustment",
    "labour_painting_rate_cap": "Labour / painting rate cap",
    "other": "Other deduction",
}


class SettlementAuditError(ValueError):
    """Raised when an audit request is malformed or unsafe to calculate."""


def _amount(value: Any, field: str, *, allow_zero: bool = True) -> Decimal:
    try:
        result = Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        raise SettlementAuditError(f"{field} must be a valid amount in INR.") from None
    if not result.is_finite() or result < 0 or (not allow_zero and result == 0) or result > MAX_AMOUNT:
        qualifier = "greater than zero" if not allow_zero else "zero or greater"
        raise SettlementAuditError(f"{field} must be {qualifier} and within the supported range.")
    return result


def _money(value: Decimal) -> str:
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def _flag(code: str, severity: str, title: str, detail: str) -> dict[str, str]:
    return {"code": code, "severity": severity, "title": title, "detail": detail}


def build_settlement_audit(
    payload: dict[str, Any], *, claim_context: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Return an evidence-oriented arithmetic and consistency review."""
    if not isinstance(payload, dict):
        raise SettlementAuditError("A JSON object is required.")

    invoice = _amount(payload.get("garage_invoice"), "garage_invoice", allow_zero=False)
    assessed = _amount(payload.get("assessed_amount"), "assessed_amount")
    payout = _amount(payload.get("actual_payout"), "actual_payout")

    raw_deductions = payload.get("deductions", [])
    if not isinstance(raw_deductions, list) or len(raw_deductions) > 20:
        raise SettlementAuditError("deductions must be a list containing at most 20 items.")

    deductions: list[dict[str, str]] = []
    deduction_total = Decimal("0.00")
    for index, item in enumerate(raw_deductions, start=1):
        if not isinstance(item, dict):
            raise SettlementAuditError(f"Deduction {index} must be an object.")
        kind = str(item.get("type", "")).strip().lower()
        if kind not in ALLOWED_DEDUCTIONS:
            raise SettlementAuditError(f"Deduction {index} has an unsupported type.")
        amount = _amount(item.get("amount"), f"deductions[{index - 1}].amount")
        reason = str(item.get("reason", "")).strip()
        clause = str(item.get("policy_clause", "")).strip()
        if len(reason) > 300 or len(clause) > 200:
            raise SettlementAuditError(f"Deduction {index} explanation is too long.")
        deduction_total += amount
        deductions.append({
            "type": kind,
            "label": DEDUCTION_LABELS[kind],
            "amount": _money(amount),
            "reason": reason,
            "policy_clause": clause,
        })

    raw_addons = payload.get("policy_add_ons", [])
    if not isinstance(raw_addons, list) or any(not isinstance(item, str) for item in raw_addons):
        raise SettlementAuditError("policy_add_ons must be a list of supported add-on names.")
    addons = sorted({item.strip().lower() for item in raw_addons})
    if any(item not in ALLOWED_ADDONS for item in addons):
        raise SettlementAuditError("One or more policy add-ons are unsupported.")

    assessment_gap = invoice - assessed
    settlement_gap = assessed - payout
    raw_calculated_payout = assessed - deduction_total
    reconciled_payout = max(raw_calculated_payout, Decimal("0.00"))
    excess_deductions = max(deduction_total - assessed, Decimal("0.00"))
    unexplained = settlement_gap - deduction_total
    potential_customer_share = invoice - payout

    flags: list[dict[str, str]] = []
    questions: list[str] = []

    if excess_deductions > CENT:
        flags.append(_flag(
            "deductions_exceed_assessment", "warning", "Deductions exceed the assessed amount",
            f"Entered deductions total ₹{_money(deduction_total)}, which is ₹{_money(excess_deductions)} more than the assessed amount of ₹{_money(assessed)}. The payable amount cannot be negative; ask the insurer to confirm whether any line is duplicated, misclassified or not actually deducted.",
        ))
        questions.append(
            f"Your itemised deductions total ₹{_money(deduction_total)}, exceeding the assessment by ₹{_money(excess_deductions)}. Please provide the calculation for each line and confirm whether any item is duplicated or treated separately from the assessed loss."
        )

    context = claim_context or {}
    claim_status = str(context.get("claim_status") or "").strip().lower()
    if claim_status and claim_status != "settled":
        readable_status = claim_status.replace("_", " ")
        flags.append(_flag(
            "claim_not_marked_settled", "info", "ClaimFlow does not mark this claim as settled",
            f"The linked claim currently has status '{readable_status}'. This review checks only the entered figures; confirm whether the payout is provisional or the final settlement amount.",
        ))
        questions.append(
            "Please confirm whether the payout amount supplied is provisional or the final settlement amount, and whether any further assessment or payment adjustment is pending."
        )

    if context.get("claim_amount") is not None:
        original_claim_amount = Decimal(str(context["claim_amount"])).quantize(CENT)
        claim_invoice_difference = invoice - original_claim_amount
        if abs(claim_invoice_difference) > CENT:
            direction = "higher" if claim_invoice_difference > 0 else "lower"
            flags.append(_flag(
                "invoice_differs_from_claim_amount", "info", "Invoice differs from the original claim amount",
                f"The garage invoice is ₹{_money(abs(claim_invoice_difference))} {direction} than the amount originally recorded on the claim. The submitted claim amount may have been an estimate; confirm that the final invoice and claim records are aligned.",
            ))
            questions.append(
                "The final garage invoice differs from the amount originally recorded when the claim was submitted. Please confirm whether the original amount was an estimate and provide the final assessed repair scope."
            )

    if context.get("coverage_amount") is not None:
        policy_limit = Decimal(str(context["coverage_amount"])).quantize(CENT)
        if invoice > policy_limit:
            flags.append(_flag(
                "invoice_above_recorded_policy_limit", "review", "Invoice exceeds the recorded policy amount",
                f"The garage invoice of ₹{_money(invoice)} is above the policy amount recorded in ClaimFlow (₹{_money(policy_limit)}). Confirm whether this field represents the applicable IDV/limit for this loss and how the policy wording applies; this comparison alone does not determine coverage.",
            ))
            questions.append(
                "The garage invoice exceeds the policy amount recorded in ClaimFlow. Please confirm the relevant sum insured/IDV, any applicable limit for this type of loss and the policy clause used in the assessment."
            )

    if assessment_gap > CENT:
        flags.append(_flag(
            "assessment_gap", "review", "Invoice and assessment differ",
            f"The garage invoice is ₹{_money(assessment_gap)} higher than the surveyor-assessed amount. This may be justified, but the reduced or disallowed repair lines should be itemised.",
        ))
        questions.append(
            f"Please share the item-wise assessment and explain which repair lines in the ₹{_money(invoice)} garage invoice were reduced or not admitted, with the reason for each."
        )
    elif assessment_gap < -CENT:
        flags.append(_flag(
            "assessment_above_invoice", "info", "Assessment is above the invoice",
            f"The assessment exceeds the garage invoice by ₹{_money(abs(assessment_gap))}. Confirm which amount is the final approved repair value.",
        ))

    missing_clause = [item for item in deductions if item["amount"] != "0.00" and not item["policy_clause"]]
    if missing_clause:
        labels = ", ".join(item["label"].lower() for item in missing_clause)
        flags.append(_flag(
            "missing_clause_reference", "review", "Deductions lack policy-clause references",
            f"No policy clause was supplied for: {labels}. Ask the insurer to identify the exact clause and calculation for each deduction.",
        ))
        questions.append(
            "For each listed deduction, please provide the exact policy clause, the applicable calculation/rate and the supporting surveyor note."
        )

    missing_reason = [item for item in deductions if item["amount"] != "0.00" and not item["reason"]]
    if missing_reason:
        labels = ", ".join(item["label"].lower() for item in missing_reason)
        flags.append(_flag(
            "missing_deduction_reason", "review", "Some deductions have no explanation",
            f"An explanation was not supplied for: {labels}.",
        ))
        questions.append(
            f"Please explain the basis and calculation for these deduction lines: {labels}."
        )

    if payout == 0:
        flags.append(_flag(
            "zero_payout_review", "warning", "No insurer payout is recorded",
            "A zero payout may represent a full repudiation, a nil settlement after deductions, or another adjustment. Do not assume which applies: request the insurer's written decision and calculation.",
        ))
        questions.extend([
            "Please confirm whether the claim was fully repudiated or accepted with a nil payout after deductions. If it was repudiated, provide the formal written repudiation letter identifying the specific policy exclusion or condition relied upon.",
            "Please provide a copy of the surveyor/loss assessor report, the item-wise assessment and the calculation supporting the nil payout.",
        ])

    if unexplained > CENT:
        flags.append(_flag(
            "unreconciled_payout", "warning", "Payout is not fully reconciled",
            f"The difference between the assessed amount and actual payout is ₹{_money(settlement_gap)}, but listed deductions total ₹{_money(deduction_total)}. ₹{_money(unexplained)} is not explained by the deductions entered.",
        ))
        questions.append(
            f"The assessed amount less the deductions listed totals ₹{_money(reconciled_payout)}, while the actual payout entered is ₹{_money(payout)}. Please reconcile the remaining ₹{_money(unexplained)} and identify any additional deduction or adjustment."
        )
    elif unexplained < -CENT and excess_deductions <= CENT:
        flags.append(_flag(
            "deductions_exceed_payout_gap", "warning", "Listed deductions exceed the payout gap",
            f"Listed deductions exceed the difference between assessment and payout by ₹{_money(abs(unexplained))}. Check for duplicate or incorrectly entered deduction lines.",
        ))

    if payout > assessed + CENT:
        flags.append(_flag(
            "payout_above_assessment", "info", "Payout exceeds the assessment",
            "The payout entered is higher than the surveyor-assessed amount. Check whether taxes, add-ons or other approved amounts are included in the figures.",
        ))

    if "zero_depreciation" in addons and any(item["type"] == "depreciation" and item["amount"] != "0.00" for item in deductions):
        flags.append(_flag(
            "zero_dep_deduction_review", "review", "Depreciation deduction needs a policy check",
            "You indicated that the policy includes Zero Depreciation, but a depreciation deduction was entered. Check the exact add-on wording, part category, limits and exceptions; ask the insurer to cite the clause used.",
        ))
        questions.append(
            "Our policy schedule indicates a Zero Depreciation add-on. Please explain the depreciation deduction, including the affected parts, rate, calculation and the specific policy/add-on clause or exception relied upon."
        )

    if "engine_protect" in addons and assessment_gap > CENT:
        flags.append(_flag(
            "engine_protect_assessment_review", "review", "Engine-protection repairs may need an item-wise assessment",
            "You indicated an Engine Protect add-on and the invoice is higher than the survey assessment. Check whether any engine, gearbox or differential repair lines, including water-ingress/hydrostatic-lock work, were reduced or not admitted. The add-on's covered causes, conditions, limits and exclusions depend on the exact wording.",
        ))
        questions.append(
            "Our policy schedule indicates an Engine Protect add-on. Please confirm whether any engine, gearbox or differential repair lines (including water-ingress or hydrostatic-lock damage) were reduced or excluded from the assessment, and provide the item-wise reasons and exact add-on clause or condition relied upon."
        )

    for kind, question in {
        "salvage": "A salvage amount was entered as a deduction. For a partial-loss retail motor claim, please explain the basis and confirm how collection/disposal of salvage was handled under the applicable IRDAI master circular and policy terms.",
        "gst_tax_adjustment": "Please provide the GST/tax calculation, separating parts and labour where relevant, and identify the tax treatment and policy basis used for this adjustment.",
        "idv_pro_rata": "Please provide the formula and exact policy clause for this IDV/pro-rata adjustment, and clarify whether it is an IDV limit or a different proportional calculation.",
        "labour_painting_rate_cap": "Please show the labour and painting rates on the garage invoice, the rates admitted in the assessment, the rate cap or schedule applied, and the policy/network basis for the difference.",
    }.items():
        if any(item["type"] == kind and item["amount"] != "0.00" for item in deductions):
            flags.append(_flag(
                f"{kind}_review", "review", f"{DEDUCTION_LABELS[kind]} needs an item-wise explanation",
                question,
            ))
            questions.append(question)

    if "consumables_cover" in addons and any(item["type"] == "consumables" and item["amount"] != "0.00" for item in deductions):
        flags.append(_flag(
            "consumables_deduction_review", "review", "Consumables deduction needs a policy check",
            "You indicated that the policy includes Consumables Cover, but a consumables deduction was entered. Check the add-on's scope, limits and exclusions before drawing a conclusion.",
        ))
        questions.append(
            "Our policy schedule indicates a Consumables Cover add-on. Please identify the consumables excluded from payment and cite the specific limit, exclusion or policy clause applied."
        )

    if not flags:
        flags.append(_flag(
            "no_obvious_mismatch", "info", "Entered figures reconcile",
            "The figures entered reconcile arithmetically and no add-on/deduction mismatch was detected. This does not confirm that the claim decision is covered or correct.",
        ))

    return {
        "totals": {
            "garage_invoice": _money(invoice),
            "surveyor_assessed": _money(assessed),
            "assessment_gap": _money(assessment_gap),
            "itemised_deductions": _money(deduction_total),
            "actual_payout": _money(payout),
            "calculated_payout": _money(reconciled_payout),
            "unexplained_difference": _money(unexplained),
            "excess_deductions": _money(excess_deductions),
            "invoice_less_payout": _money(potential_customer_share),
        },
        "deductions": deductions,
        "policy_add_ons": addons,
        "flags": flags,
        "questions_to_ask": questions,
        "disclaimer": (
            "This is an arithmetic and consistency check based only on the figures and add-ons entered by the user. "
            "It does not determine coverage, prove insurer error, or replace the actual policy wording, schedule, survey report or professional advice."
        ),
    }
