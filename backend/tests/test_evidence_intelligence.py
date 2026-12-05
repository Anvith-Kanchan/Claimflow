from app.evidence_intelligence import (
    build_document_completeness,
    build_escalation_dossier,
    compare_repair_line_items,
)


def test_document_completeness_identifies_required_missing_documents():
    result = build_document_completeness([
        {"type": "garage_invoice", "provided": True, "source_name": "invoice.pdf", "page": 1},
        {"type": "surveyor_report", "provided": True, "source_name": "survey.pdf", "page": 3},
    ])
    assert result["required_provided"] == 2
    assert "settlement_advice" in result["required_missing"]
    assert result["ready_for_reconciliation"] is False


def test_document_completeness_ready_only_when_all_four_core_sources_present():
    result = build_document_completeness([
        {"type": kind, "provided": True}
        for kind in ("garage_invoice", "surveyor_report", "settlement_advice", "policy_schedule")
    ])
    assert result["ready_for_reconciliation"] is True
    assert result["completion_percent"] == 100


def test_line_item_comparison_detects_unmatched_and_similar_lines():
    result = compare_repair_line_items(
        [{"description": "Front bumper replacement", "amount": "12000"}, {"description": "Left headlamp assembly", "amount": "8500"}],
        [{"description": "Front bumper repair", "amount": "7000"}],
    )
    assert result["unmatched_invoice_lines"] >= 1
    assert any(row["status"] == "possible_match_review" for row in result["matches"])


def test_line_item_comparison_is_one_to_one():
    result = compare_repair_line_items(
        [{"description": "Front bumper replacement", "amount": "12000"}, {"description": "Front bumper repaint", "amount": "4000"}],
        [{"description": "Front bumper repair", "amount": "7000"}],
    )
    matched = [row for row in result["matches"] if row["assessment_line"]]
    assert len({row["assessment_line"]["index"] for row in matched}) == len(matched)


def test_dossier_contains_source_references_and_does_not_claim_wrongdoing():
    result = build_escalation_dossier("CLM-1", {
        "totals": {"garage_invoice": "1000.00", "surveyor_assessed": "800.00", "itemised_deductions": "200.00", "actual_payout": "500.00", "unexplained_difference": "100.00"},
        "flags": [{"code": "unreconciled_payout"}],
        "questions_to_ask": ["Please explain the remaining difference."],
    }, [{"label": "Settlement advice", "source_name": "advice.pdf", "page": 2}])
    assert "advice.pdf, page 2" in result["body"]
    assert "does not allege wrongdoing" in result["body"]
