"""Deterministic helpers for document completeness and evidence-led resolution."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

MAX_LINE_AMOUNT = Decimal("999999999999.99")

DOCUMENTS = [
    ("garage_invoice", "Final garage invoice", True, "Confirms the repairer's billed amount and line items."),
    ("surveyor_report", "Surveyor / loss assessor report", True, "Explains the assessed repair scope and reductions."),
    ("settlement_advice", "Insurer settlement advice", True, "Shows the approved amount, deductions and payout."),
    ("policy_schedule", "Policy schedule / certificate", True, "Confirms the policy period, IDV and selected add-ons."),
    ("endorsements", "Relevant endorsements / add-on wording", False, "Clarifies limits, exclusions and add-on conditions."),
    ("repair_photos", "Repair / damage photographs", False, "May help explain disputed repair lines."),
    ("payment_proof", "Bank credit / payment proof", False, "Confirms the amount actually received."),
    ("insurer_correspondence", "Insurer email / SMS correspondence", False, "Preserves written clarifications and requests."),
]

def _money(value: Any, field: str) -> Decimal:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} must be a valid non-negative INR amount.") from None
    if not amount.is_finite() or amount < 0 or amount > MAX_LINE_AMOUNT:
        raise ValueError(f"{field} must be a valid non-negative INR amount within the supported range.")
    return amount

def build_document_completeness(raw_documents: Any) -> dict[str, Any]:
    if not isinstance(raw_documents, list) or len(raw_documents) > len(DOCUMENTS):
        raise ValueError("documents must be a list of supported document checklist items.")
    supplied = {}
    for item in raw_documents:
        if not isinstance(item, dict):
            raise ValueError("Each document checklist item must be an object.")
        kind = str(item.get("type") or "").strip()
        if kind not in {record[0] for record in DOCUMENTS}:
            raise ValueError(f"Unsupported document type: {kind or 'blank'}.")
        source_name = str(item.get("source_name") or "").strip()[:180]
        page = item.get("page")
        if page is not None and (isinstance(page, bool) or not isinstance(page, int) or page < 1 or page > 10_000):
            raise ValueError("Document page references must be positive integers.")
        if kind in supplied:
            raise ValueError(f"Document type {kind} may be supplied only once.")
        supplied[kind] = {
            "provided": item.get("provided") is True,
            "source_name": source_name or None,
            "page": page,
        }
    checklist = []
    for kind, label, required, purpose in DOCUMENTS:
        value = supplied.get(kind, {"provided": False, "source_name": None, "page": None})
        checklist.append({
            "type": kind,
            "label": label,
            "required_for_reconciliation": required,
            "provided": value["provided"],
            "source_name": value["source_name"],
            "page": value["page"],
            "purpose": purpose,
        })
    required_count = sum(1 for row in checklist if row["required_for_reconciliation"])
    required_provided = sum(1 for row in checklist if row["required_for_reconciliation"] and row["provided"])
    missing = [row["type"] for row in checklist if row["required_for_reconciliation"] and not row["provided"]]
    return {
        "items": checklist,
        "required_count": required_count,
        "required_provided": required_provided,
        "required_missing": missing,
        "completion_percent": round(required_provided / required_count * 100) if required_count else 100,
        "ready_for_reconciliation": not missing,
        "notice": "Completeness is a document-presence check only. It does not establish authenticity, correctness or legal sufficiency.",
    }

def _normalise_description(value: Any) -> str:
    text = str(value or "").lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def _description_similarity(left: str, right: str) -> float:
    a, b = _normalise_description(left), _normalise_description(right)
    if not a or not b:
        return 0.0
    a_tokens, b_tokens = set(a.split()), set(b.split())
    jaccard = len(a_tokens & b_tokens) / max(1, len(a_tokens | b_tokens))
    sequence = SequenceMatcher(None, a, b).ratio()
    return round(0.6 * jaccard + 0.4 * sequence, 4)

def compare_repair_line_items(invoice_lines: Any, assessment_lines: Any) -> dict[str, Any]:
    if not isinstance(invoice_lines, list) or not isinstance(assessment_lines, list):
        raise ValueError("invoice_lines and assessment_lines must be arrays.")
    if len(invoice_lines) > 100 or len(assessment_lines) > 100:
        raise ValueError("Line-item comparison is limited to 100 lines per document.")
    def parse(rows: list[Any], label: str):
        parsed = []
        for index, item in enumerate(rows):
            if not isinstance(item, dict):
                raise ValueError(f"{label} line {index + 1} must be an object.")
            description = str(item.get("description") or "").strip()[:240]
            if not description:
                raise ValueError(f"{label} line {index + 1} needs a description.")
            amount = _money(item.get("amount"), f"{label}[{index}].amount")
            parsed.append({"index": index, "description": description, "amount": amount})
        return parsed
    invoices = parse(invoice_lines, "invoice_lines")
    assessments = parse(assessment_lines, "assessment_lines")
    pairs = []
    for invoice in invoices:
        for assessed in assessments:
            pairs.append((_description_similarity(invoice["description"], assessed["description"]), invoice["index"], assessed["index"]))
    pairs.sort(reverse=True)
    used_invoice, used_assessed, matches = set(), set(), []
    for score, invoice_index, assessed_index in pairs:
        if invoice_index in used_invoice or assessed_index in used_assessed or score < 0.34:
            continue
        used_invoice.add(invoice_index)
        used_assessed.add(assessed_index)
        invoice, assessed = invoices[invoice_index], assessments[assessed_index]
        difference = invoice["amount"] - assessed["amount"]
        matches.append({
            "invoice_line": {"index": invoice_index, "description": invoice["description"], "amount": str(invoice["amount"])},
            "assessment_line": {"index": assessed_index, "description": assessed["description"], "amount": str(assessed["amount"])},
            "description_similarity": score,
            "status": "matched" if score >= 0.72 else "possible_match_review",
            "amount_difference": str(difference.quantize(Decimal("0.01"))),
            "needs_human_review": True,
        })
    for invoice in invoices:
        if invoice["index"] not in used_invoice:
            matches.append({
                "invoice_line": {"index": invoice["index"], "description": invoice["description"], "amount": str(invoice["amount"])},
                "assessment_line": None,
                "description_similarity": 0,
                "status": "not_found_in_assessment",
                "amount_difference": str(invoice["amount"]),
                "needs_human_review": True,
            })
    for assessed in assessments:
        if assessed["index"] not in used_assessed:
            matches.append({
                "invoice_line": None,
                "assessment_line": {"index": assessed["index"], "description": assessed["description"], "amount": str(assessed["amount"])},
                "description_similarity": 0,
                "status": "assessment_only_line",
                "amount_difference": str(-assessed["amount"]),
                "needs_human_review": True,
            })
    return {
        "matches": matches,
        "invoice_line_count": len(invoices),
        "assessment_line_count": len(assessments),
        "unmatched_invoice_lines": sum(1 for row in matches if row["status"] == "not_found_in_assessment"),
        "unmatched_assessment_lines": sum(1 for row in matches if row["status"] == "assessment_only_line"),
        "notice": "Description similarity is only a suggestion. Check quantities, part numbers, labour units, taxes, depreciation and the original documents before treating a line as reduced or omitted.",
    }

def build_escalation_dossier(
    claim_number: str,
    audit_result: dict[str, Any],
    evidence_refs: Any = None,
    line_comparison: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(audit_result, dict) or not isinstance(audit_result.get("totals"), dict):
        raise ValueError("A completed settlement audit result is required.")
    refs = []
    if evidence_refs is not None:
        if not isinstance(evidence_refs, list) or len(evidence_refs) > 50:
            raise ValueError("evidence_refs must be a list of at most 50 source references.")
        for item in evidence_refs:
            if not isinstance(item, dict):
                raise ValueError("Each evidence reference must be an object.")
            label = str(item.get("label") or "").strip()[:160]
            source = str(item.get("source_name") or "").strip()[:180]
            page = item.get("page")
            excerpt = str(item.get("excerpt") or "").strip()[:500]
            if not label or not source:
                raise ValueError("Each evidence reference needs a label and source name.")
            if page is not None and (isinstance(page, bool) or not isinstance(page, int) or page < 1):
                raise ValueError("Evidence page references must be positive integers.")
            refs.append({"label": label, "source_name": source, "page": page, "excerpt": excerpt or None})
    totals = audit_result["totals"]
    flags = audit_result.get("flags", [])
    questions = audit_result.get("questions_to_ask", [])
    subject = f"Request for itemised motor-claim settlement explanation – {claim_number}"
    body = [
        f"Claim reference: {claim_number}",
        "",
        "I request a written, item-wise explanation of the assessment and settlement for this claim.",
        f"Garage invoice: ₹{totals.get('garage_invoice', 'not supplied')}",
        f"Surveyor-assessed amount: ₹{totals.get('surveyor_assessed', 'not supplied')}",
        f"Itemised deductions entered: ₹{totals.get('itemised_deductions', 'not supplied')}",
        f"Actual payout entered: ₹{totals.get('actual_payout', 'not supplied')}",
        f"Unexplained difference calculated by ClaimFlow: ₹{totals.get('unexplained_difference', 'not supplied')}",
        "",
        "Please identify the repair lines reduced or not admitted, provide the calculation and supporting surveyor note for each deduction, and cite the exact policy wording / schedule / endorsement relied upon.",
    ]
    if questions:
        body += ["", "Specific questions for clarification:"] + [f"- {str(question)}" for question in questions[:30]]
    if refs:
        body += ["", "Source references supplied for this draft:"] + [
            f"- {ref['label']}: {ref['source_name']}" + (f", page {ref['page']}" if ref["page"] else "")
            + (f" — {ref['excerpt']}" if ref["excerpt"] else "")
            for ref in refs
        ]
    if line_comparison and isinstance(line_comparison.get("matches"), list):
        unresolved_lines = [row for row in line_comparison["matches"] if row.get("status") != "matched"]
        if unresolved_lines:
            body += ["", "Line-item comparisons requiring review:"] + [
                f"- {row.get('status')}: "
                + (row.get("invoice_line") or {}).get("description", "No invoice line")
                + " / " + (row.get("assessment_line") or {}).get("description", "No assessment match")
                for row in unresolved_lines[:20]
            ]
    body += [
        "",
        "This request seeks clarification and supporting documents. It does not allege wrongdoing or determine coverage. Please provide the insurer's formal decision and grievance reference, if applicable.",
        "",
        "Regards,",
        "[Policyholder name]",
    ]
    return {
        "claim_number": claim_number,
        "subject": subject,
        "body": "\n".join(body),
        "evidence_references": refs,
        "flag_count": len(flags) if isinstance(flags, list) else 0,
        "is_draft_only": True,
        "notice": "Review and edit this draft before sending. ClaimFlow does not send or file grievances and does not determine legal eligibility or claim coverage.",
    }
