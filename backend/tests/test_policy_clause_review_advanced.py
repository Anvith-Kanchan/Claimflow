import pytest

from app.policy_clause_review import build_policy_clause_review


def test_salvage_query_does_not_return_generic_period_of_cover_passage():
    result = build_policy_clause_review(
        [{"page": 1, "text": "This policy describes the insured vehicle and period of cover."}],
        [{"type": "salvage", "reason": "Salvage deduction"}],
    )
    assert result["deductions"][0]["status"] == "no_candidate_found"


def test_salvage_synonym_returns_relevant_residual_value_passage():
    result = build_policy_clause_review(
        [{"page": 2, "text": "SECTION V — SALVAGE\nWhere residual value is retained by the insured, the salvage value shall be itemised in the settlement."}],
        [{"type": "salvage", "reason": "Salvage amount retained"}],
    )
    finding = result["deductions"][0]
    assert finding["status"] == "candidate_passages_found"
    assert "residual value" in finding["candidates"][0]["excerpt"].lower()


def test_explicit_clause_reference_resolves_to_unique_heading():
    result = build_policy_clause_review(
        [{"page": 1, "text": "SECTION I — DEDUCTIONS\nThis compulsory excess deduction is subject to Clause 7.2.\n\nCLAUSE 7.2\nCompulsory excess applies for each admissible claim."}],
        [{"type": "compulsory_deductible", "reason": "Compulsory excess"}],
    )
    finding = result["deductions"][0]
    assert finding["candidates"]
    assert any(link["resolution_status"] == "resolved" for link in finding["candidates"][0]["reference_links"])


def test_missing_explicit_reference_is_reported_unresolved():
    result = build_policy_clause_review(
        [{"page": 1, "text": "SECTION I — DEPRECIATION\nDepreciation is subject to Clause 9.8."}],
        [{"type": "depreciation", "reason": "Depreciation on parts"}],
    )
    finding = result["deductions"][0]
    assert finding["unresolved_references"]
    assert finding["unresolved_references"][0]["resolution_status"] == "unresolved"


def test_context_is_labelled_as_unverified_unless_explicitly_linked():
    result = build_policy_clause_review(
        [{"page": 1, "text": "SECTION I — DEPRECIATION\nDepreciation applies to parts.\n\nSECTION II — EXCLUSIONS\nFlood damage is excluded."}],
        [{"type": "depreciation", "reason": "Depreciation"}],
    )
    context = result["deductions"][0]["related_context"]
    assert all(row["relationship"] in {"explicit_reference", "context_only_unverified"} for row in context)
    assert any(row["relationship"] == "context_only_unverified" for row in context)


def test_lexical_retrieval_does_not_depend_on_optional_embedding_package(monkeypatch):
    monkeypatch.setenv("CLAIMFLOW_EMBEDDINGS_ENABLED", "false")
    monkeypatch.setenv("CLAIMFLOW_RERANKER_ENABLED", "false")
    result = build_policy_clause_review(
        [{"page": 1, "text": "SECTION I — CONSUMABLES\nConsumables include lubricants and fasteners."}],
        [{"type": "consumables", "reason": "Consumables deduction"}],
    )
    assert result["deductions"][0]["status"] == "candidate_passages_found"
    assert result["model_status"]["policy_text_sent_to_hosted_model"] is False


def test_bge_query_instruction_is_applied_only_to_the_query(monkeypatch):
    import app.policy_clause_review as retrieval

    captured = {}

    class FakeEmbeddingModel:
        def passage_embed(self, passages):
            captured["passages"] = list(passages)
            return [[1.0, 0.0], [0.0, 1.0]]

        def query_embed(self, query):
            captured["query"] = query
            return [[1.0, 0.0]]

    monkeypatch.setenv("CLAIMFLOW_EMBEDDINGS_ENABLED", "true")
    monkeypatch.setenv("CLAIMFLOW_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    monkeypatch.delenv("CLAIMFLOW_EMBEDDING_QUERY_PREFIX", raising=False)
    monkeypatch.delenv("CLAIMFLOW_EMBEDDING_PASSAGE_PREFIX", raising=False)
    monkeypatch.setattr(retrieval, "_load_embedding_model", lambda _name: FakeEmbeddingModel())

    ranked, scores, status = retrieval._dense_rank(
        [
            {"heading": "Clause 1", "excerpt": "Depreciation on replacement parts"},
            {"heading": "Clause 2", "excerpt": "Compulsory deductible"},
        ],
        "age deduction",
    )

    assert status == "enabled_local"
    assert ranked[0] == 0
    assert scores[0] == 1.0
    assert captured["query"].startswith("Represent this sentence for searching relevant passages: ")
    assert all(not passage.startswith("Represent this sentence") for passage in captured["passages"])


def test_local_cross_encoder_can_rerank_contextual_policy_leads(monkeypatch):
    import app.policy_clause_review as retrieval

    class FakeReranker:
        def rerank(self, query, documents):
            assert len(documents) == 2
            # Prefer the endorsement lead to the generic exclusion lead.
            return [0.1, 0.9]

    monkeypatch.setenv("CLAIMFLOW_RERANKER_ENABLED", "true")
    monkeypatch.setenv("CLAIMFLOW_RERANKER_MODEL", "fake/local-reranker")
    monkeypatch.setattr(retrieval, "_load_reranker", lambda _name: FakeReranker())

    pages = [{"page": 1, "text": (
        "SECTION I — DEPRECIATION\\n"
        "Depreciation applies to eligible replacement parts.\\n\\n"
        "SECTION II — EXCLUSIONS\\n"
        "Flood damage is excluded from this policy.\\n\\n"
        "ENDORSEMENT OD-4\\n"
        "The waiver applies to eligible parts and remains subject to limits."
    )}]
    excerpts = retrieval._source_excerpts(pages)
    primary = next(item for item in excerpts if "Depreciation applies" in item["excerpt"])
    reference_index = retrieval._reference_index(excerpts)
    context = retrieval._context_for_candidate(primary, excerpts, reference_index)
    context_only = [item for item in context if item["relationship"] == "context_only_unverified"]

    assert len(context_only) == 2
    ranked, status = retrieval._cross_encoder_rank("depreciation on replacement parts", context_only)

    assert status == "enabled_local"
    assert ranked == [1, 0]
    ordered = [context_only[index] for index in ranked]
    assert "waiver applies" in ordered[0]["excerpt"].lower()
    assert all(item["relationship"] == "context_only_unverified" for item in ordered)
