from app.document_extraction import build_extraction_draft


def test_extraction_draft_verifies_quoted_evidence_against_source_page():
    source_pages = [{"page": 1, "text": "Final garage invoice total: ₹42,500.00"}]
    parsed = {
        "document_type": "garage_invoice",
        "fields": {
            "garage_invoice": {
                "value": "42,500.00",
                "page": 1,
                "evidence": "Final garage invoice total: ₹42,500.00",
            },
            "assessed_amount": {"value": None, "page": None, "evidence": ""},
            "actual_payout": {"value": None, "page": None, "evidence": ""},
        },
        "deductions": [],
        "warnings": [],
    }

    draft = build_extraction_draft(parsed, source_pages, "garage-invoice.pdf")

    assert draft["requires_human_confirmation"] is True
    assert draft["fields"]["garage_invoice"]["value"] == "42500.00"
    assert draft["fields"]["garage_invoice"]["page"] == 1
    assert draft["fields"]["garage_invoice"]["evidence_verified"] is True
    assert draft["source_is_not_saved"] is True


def test_extraction_draft_marks_unverified_quotes_and_invalid_amounts():
    source_pages = [{"page": None, "text": "Invoice total is ₹42,500"}]
    parsed = {
        "fields": {
            "garage_invoice": {"value": "999999", "evidence": "Amount 999999"},
            "assessed_amount": {"value": "₹42,500", "evidence": "Invoice total is ₹42,500"},
            "actual_payout": {"value": "NIL", "evidence": ""},
        },
        "deductions": [{
            "type": "invented_category",
            "amount": "1,000",
            "reason": "Adjustment",
            "evidence": "not present in source",
        }],
    }

    draft = build_extraction_draft(parsed, source_pages, "pasted.txt")

    assert draft["fields"]["garage_invoice"]["evidence_verified"] is False
    assert draft["fields"]["assessed_amount"]["value"] == "42500.00"
    assert draft["fields"]["assessed_amount"]["evidence_verified"] is True
    assert draft["fields"]["actual_payout"]["value"] is None
    assert draft["deductions"][0]["type"] == "other"
    assert draft["deductions"][0]["evidence_verified"] is False


def test_extraction_endpoint_returns_structured_draft_without_saving_source(
    app, client, customer_headers, monkeypatch
):
    from app import routes

    app.config["OPENAI_API_KEY"] = "test-key"
    fake_draft = {
        "source_name": "email.txt",
        "document_type": "settlement_statement",
        "fields": {
            "garage_invoice": {"value": "42500.00", "page": None, "evidence": "Invoice ₹42,500", "evidence_verified": True},
            "assessed_amount": {"value": "36400.00", "page": None, "evidence": "Assessed ₹36,400", "evidence_verified": True},
            "actual_payout": {"value": "28900.00", "page": None, "evidence": "Paid ₹28,900", "evidence_verified": True},
        },
        "deductions": [],
        "warnings": [],
        "requires_human_confirmation": True,
        "source_is_not_saved": True,
    }
    monkeypatch.setattr(routes, "extract_with_openai", lambda *args, **kwargs: fake_draft)

    created = client.post(
        "/api/claims",
        json={
            "policy_number": "POL-TEST-001",
            "incident_date": "2026-12-01",
            "claim_amount": 42500,
            "description": "The rear bumper was damaged during a parking incident.",
        },
        headers=customer_headers,
    )
    claim_id = created.json["item"]["id"]
    response = client.post(
        f"/api/claims/{claim_id}/settlement-extraction",
        json={"source_text": "Invoice ₹42,500. Assessed ₹36,400. Paid ₹28,900."},
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json["item"]["requires_human_confirmation"] is True
    assert response.json["item"]["source_is_not_saved"] is True
    assert response.json["item"]["fields"]["actual_payout"]["value"] == "28900.00"


def test_extraction_endpoint_requires_configured_api_key(client, customer_headers):
    created = client.post(
        "/api/claims",
        json={
            "policy_number": "POL-TEST-001",
            "incident_date": "2026-12-01",
            "claim_amount": 42500,
            "description": "The rear bumper was damaged during a parking incident.",
        },
        headers=customer_headers,
    )
    claim_id = created.json["item"]["id"]
    response = client.post(
        f"/api/claims/{claim_id}/settlement-extraction",
        json={"source_text": "Invoice ₹42,500"},
        headers=customer_headers,
    )

    assert response.status_code == 503
    assert response.json["error"]["code"] == "extraction_not_configured"



def test_extraction_evidence_must_contain_the_extracted_amount():
    source_pages = [{"page": 1, "text": "Invoice total: ₹42,500.00"}]
    parsed = {
        "document_type": "garage_invoice",
        "fields": {
            "garage_invoice": {
                "value": "99999.00",
                "page": 1,
                "evidence": "Invoice total: ₹42,500.00",
            },
            "assessed_amount": {"value": None, "page": None, "evidence": ""},
            "actual_payout": {"value": None, "page": None, "evidence": ""},
        },
        "deductions": [],
        "warnings": [],
    }

    draft = build_extraction_draft(parsed, source_pages, "invoice.pdf")

    assert draft["fields"]["garage_invoice"]["value"] == "99999.00"
    assert draft["fields"]["garage_invoice"]["evidence_verified"] is False
    assert draft["fields"]["garage_invoice"]["evidence"] == "Invoice total: ₹42,500.00"


def test_extraction_schema_requires_all_fields_and_rejects_extra_properties():
    from app.document_extraction import EXTRACTION_SCHEMA

    fields = EXTRACTION_SCHEMA["properties"]["fields"]
    assert set(fields["required"]) == {"garage_invoice", "assessed_amount", "actual_payout"}
    assert fields["additionalProperties"] is False
    assert EXTRACTION_SCHEMA["additionalProperties"] is False



def test_image_signature_validation_accepts_png_and_rejects_mismatched_extensions():
    import pytest
    from app.document_extraction import DocumentExtractionError, read_image_mime

    assert read_image_mime(b"\\x89PNG\\r\\n\\x1a\\nrest", "invoice.png") == "image/png"
    assert read_image_mime(b"\\xff\\xd8\\xffrest", "invoice.jpg") == "image/jpeg"
    assert read_image_mime(b"RIFF0000WEBPrest", "invoice.webp") == "image/webp"
    with pytest.raises(DocumentExtractionError, match="does not match"):
        read_image_mime(b"not a png", "invoice.png")


def test_image_extraction_is_explicitly_marked_for_visual_review():
    parsed = {
        "document_type": "garage_invoice",
        "fields": {
            "garage_invoice": {"value": "42500", "page": 1, "evidence": "Total ₹42,500"},
            "assessed_amount": {"value": None, "page": None, "evidence": ""},
            "actual_payout": {"value": None, "page": None, "evidence": ""},
        },
        "deductions": [],
        "warnings": [],
    }

    draft = build_extraction_draft(parsed, [], "invoice.jpg", visual_source=True)

    assert draft["source_verification_mode"] == "visual_review"
    assert draft["fields"]["garage_invoice"]["evidence_verified"] is False
    assert any("Visually verify" in warning for warning in draft["warnings"])
