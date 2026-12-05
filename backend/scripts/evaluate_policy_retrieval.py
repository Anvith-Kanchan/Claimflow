"""Evaluate the small synthetic policy retrieval fixture set.

Run from the repository root:
    python backend/scripts/evaluate_policy_retrieval.py

Metrics are a regression aid only. The included fictional data does not measure
real-world policy retrieval quality.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = BACKEND_ROOT.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.policy_clause_review import build_policy_clause_review  # noqa: E402


def evaluate_dataset(dataset: dict, k: int = 3) -> dict:
    positive = []
    precision_hits = 0
    precision_slots = 0
    reciprocal_ranks = []
    negative_cases = 0
    negative_false_positives = 0
    context_hits = 0
    context_slots = 0
    context_expected_count = 0

    for case in dataset.get("cases", []):
        result = build_policy_clause_review(
            [{"page": 1, "text": case["policy_text"]}],
            [{"type": case["category"], "reason": case["query"]}],
            source_name=case["id"],
        )
        finding = result["deductions"][0]
        candidates = finding["candidates"][:k]
        relevant_phrase = case.get("relevant_passage_contains")
        if relevant_phrase:
            candidate_hits = [
                index for index, candidate in enumerate(candidates, start=1)
                if relevant_phrase.lower() in candidate["excerpt"].lower()
            ]
            positive.append(bool(candidate_hits))
            precision_hits += len(candidate_hits)
            precision_slots += k
            reciprocal_ranks.append(1 / candidate_hits[0] if candidate_hits else 0.0)
        else:
            negative_cases += 1
            if finding["candidates"]:
                negative_false_positives += 1
            if case.get("expected_status") == "no_candidate_found" and finding["status"] != "no_candidate_found":
                negative_false_positives += 0  # reported through the candidate-rate metric

        expected_context = [item.lower() for item in case.get("expected_context_contains", [])]
        if expected_context:
            contexts = finding["related_context"]
            context_slots += len(contexts)
            context_expected_count += len(expected_context)
            for expected in expected_context:
                if any(expected in context["excerpt"].lower() for context in contexts):
                    context_hits += 1

    return {
        "cases": len(dataset.get("cases", [])),
        "positive_cases": len(positive),
        "recall_at_k": sum(positive) / len(positive) if positive else None,
        "precision_at_k": precision_hits / precision_slots if precision_slots else None,
        "mrr": sum(reciprocal_ranks) / len(reciprocal_ranks) if reciprocal_ranks else None,
        "negative_cases": negative_cases,
        "negative_false_positive_rate": negative_false_positives / negative_cases if negative_cases else None,
        "context_recall": context_hits / context_expected_count if context_expected_count else None,
        "context_precision": context_hits / context_slots if context_slots else None,
        "metric_note": "Synthetic regression metrics only; annotate a diverse real-policy set with domain experts before making quality claims.",
    }


def main() -> None:
    dataset_path = REPOSITORY_ROOT / "docs" / "evaluation" / "policy-retrieval-regression.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    print(json.dumps(evaluate_dataset(dataset), indent=2))


if __name__ == "__main__":
    main()
