from io import BytesIO

import pytest

from app.policy_clause_review import PolicyClauseReviewError, build_policy_clause_review


def test_policy_review_returns_category_specific_passages_with_page_references():
    source_pages = [
        {
            "page": 2,
            "text": (
                "SECTION I — DEPRECIATION\n"
                "Depreciation on replaced parts shall be applied according to the schedule "
                "in this policy, subject to the applicable endorsement and exceptions.\n\n"
                "SECTION I — COMPULSORY DEDUCTIBLE\n"
                "The compulsory deductible shown in the policy schedule shall be borne "
                "by the insured for each claim."
            ),
        }
    ]

    result = build_policy_clause_review(
        source_pages,
        [
            {"type": "depreciation", "reason": "Depreciation on plastic replacement parts"},
            {"type": "compulsory_deductible", "reason": "Compulsory deductible"},
        ],
        "sample-policy.pdf",
    )

    depreciation, deductible = result["deductions"]
    assert result["source_is_not_saved"] is True
    assert result["processing"] == "local_keyword_retrieval"
    assert depreciation["status"] == "candidate_passages_found"
    assert depreciation["candidates"][0]["page"] == 2
    assert "SECTION I — DEPRECIATION" == depreciation["candidates"][0]["heading"]
    assert "depreciation" in depreciation["candidates"][0]["excerpt"].lower()
    assert deductible["status"] == "candidate_passages_found"
    assert any("compulsory deductible" in item["excerpt"].lower() for item in deductible["candidates"])


def test_no_candidate_is_not_reported_as_proof_that_a_clause_is_absent():
    result = build_policy_clause_review(
        [{"page": 1, "text": "This policy describes the insured vehicle and period of cover."}],
        [{"type": "salvage", "reason": "Salvage deduction"}],
    )

    item = result["deductions"][0]
    assert item["status"] == "no_candidate_found"
    assert item["candidates"] == []
    assert "does not prove" in result["notice"].lower()


def test_other_category_uses_the_user_reason_as_the_search_query():
    result = build_policy_clause_review(
        [{"page": 1, "text": "The insurer may apply a betterment contribution where new parts improve the vehicle."}],
        [{"type": "other", "reason": "Betterment contribution"}],
    )
    assert result["deductions"][0]["status"] == "candidate_passages_found"


@pytest.mark.parametrize(
    "source_pages,deductions,message",
    [
        ([{"page": 1, "text": "Policy text"}], [], "between 1 and 20"),
        ([{"page": 1, "text": "Policy text"}], [{"type": "not-a-category"}], "unsupported category"),
        ([{"page": 1, "text": " " * 30_001}], [{"type": "other", "reason": "something"}], "30,000"),
        ([], [{"type": "depreciation"}], "selectable text"),
    ],
)
def test_policy_review_rejects_invalid_inputs(source_pages, deductions, message):
    with pytest.raises(PolicyClauseReviewError, match=message):
        build_policy_clause_review(source_pages, deductions)


def create_claim(client, headers):
    response = client.post(
        "/api/claims",
        json={
            "policy_number": "POL-TEST-001",
            "incident_date": "2026-12-01",
            "claim_amount": 25000,
            "description": "The front bumper was damaged in a road incident.",
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json["item"]["id"]


def test_policy_clause_endpoint_works_without_an_openai_api_key_and_does_not_save_source(
    app, client, customer_headers
):
    from app.models import ClaimHistory, SettlementAuditRecord

    app.config["OPENAI_API_KEY"] = None
    claim_id = create_claim(client, customer_headers)
    with app.app_context():
        history_before = ClaimHistory.query.count()
    response = client.post(
        f"/api/claims/{claim_id}/policy-clause-review",
        json={
            "source_name": "customer-policy.txt",
            "source_text": (
                "SECTION I — DEPRECIATION\n"
                "Depreciation on replaced parts is applied at the rate shown in the policy schedule."
            ),
            "deductions": [{"type": "depreciation", "reason": "Depreciation on parts"}],
        },
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json["item"]["source_is_not_saved"] is True
    assert response.json["item"]["deductions"][0]["status"] == "candidate_passages_found"
    with app.app_context():
        assert SettlementAuditRecord.query.count() == 0
        assert ClaimHistory.query.count() == history_before


def test_policy_clause_endpoint_enforces_claim_ownership(client, customer_headers, other_headers):
    claim_id = create_claim(client, customer_headers)
    response = client.post(
        f"/api/claims/{claim_id}/policy-clause-review",
        json={
            "source_text": "Depreciation on parts is described here.",
            "deductions": [{"type": "depreciation", "reason": "Parts"}],
        },
        headers=other_headers,
    )
    assert response.status_code == 404


def test_policy_clause_endpoint_accepts_selectable_text_pdf_without_api_key(
    app, client, customer_headers, monkeypatch
):
    from app import routes

    app.config["OPENAI_API_KEY"] = None
    claim_id = create_claim(client, customer_headers)
    monkeypatch.setattr(
        routes,
        "read_pdf_pages",
        lambda _bytes, _filename: [
            {"page": 3, "text": "SECTION I — COMPULSORY DEDUCTIBLE\nThe compulsory deductible shown in the schedule applies."}
        ],
    )
    response = client.post(
        f"/api/claims/{claim_id}/policy-clause-review",
        data={
            "file": (BytesIO(b"%PDF-test-content"), "policy.pdf"),
            "deductions": '[{"type":"compulsory_deductible","reason":"Compulsory deductible"}]',
        },
        content_type="multipart/form-data",
        headers=customer_headers,
    )
    assert response.status_code == 200
    candidate = response.json["item"]["deductions"][0]["candidates"][0]
    assert candidate["page"] == 3


def test_policy_clause_endpoint_rejects_non_pdf_upload(client, customer_headers):
    claim_id = create_claim(client, customer_headers)
    response = client.post(
        f"/api/claims/{claim_id}/policy-clause-review",
        data={
            "file": (BytesIO(b"not a PDF"), "policy.docx"),
            "deductions": '[{"type":"depreciation","reason":"Parts"}]',
        },
        content_type="multipart/form-data",
        headers=customer_headers,
    )
    assert response.status_code == 400


def test_policy_clause_endpoint_rejects_oversized_pdf(client, customer_headers):
    claim_id = create_claim(client, customer_headers)
    response = client.post(
        f"/api/claims/{claim_id}/policy-clause-review",
        data={
            "file": (BytesIO(b"%PDF" + b"x" * (4 * 1024 * 1024)), "policy.pdf"),
            "deductions": '[{"type":"depreciation","reason":"Parts"}]',
        },
        content_type="multipart/form-data",
        headers=customer_headers,
    )
    assert response.status_code == 413
