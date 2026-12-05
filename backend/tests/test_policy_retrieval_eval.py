import json
from pathlib import Path

from app.policy_clause_review import build_policy_clause_review


FIXTURES = Path(__file__).resolve().parents[2] / "docs" / "evaluation" / "policy-retrieval-regression.json"


def test_policy_retrieval_regression_finds_labelled_passages_and_rejects_negatives():
    dataset = json.loads(FIXTURES.read_text(encoding="utf-8"))
    for case in dataset["cases"]:
        result = build_policy_clause_review(
            [{"page": 1, "text": case["policy_text"]}],
            [{"type": case["category"], "reason": case["query"]}],
        )
        finding = result["deductions"][0]
        if case.get("expected_status") == "no_candidate_found":
            assert finding["status"] == "no_candidate_found", case["id"]
        else:
            assert finding["status"] == "candidate_passages_found", case["id"]
            assert any(case["relevant_passage_contains"].lower() in item["excerpt"].lower() for item in finding["candidates"]), case["id"]
        for expected_context in case.get("expected_context_contains", []):
            assert any(expected_context.lower() in item["excerpt"].lower() for item in finding["related_context"]), case["id"]


def test_policy_retrieval_regression_script_reports_ranked_metrics():
    from scripts.evaluate_policy_retrieval import evaluate_dataset

    dataset = json.loads(FIXTURES.read_text(encoding="utf-8"))
    metrics = evaluate_dataset(dataset)
    assert metrics["recall_at_k"] == 1.0
    assert metrics["negative_false_positive_rate"] == 0.0
    assert metrics["context_recall"] == 1.0
