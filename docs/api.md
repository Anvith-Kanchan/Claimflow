# API reference

Base URL: `http://localhost:5000/api` in local development.

All authenticated routes require `Authorization: Bearer <access_token>`.

## Health check

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/health` | Public | API liveness check |

## Authentication

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/auth/login` | Public | Exchange demo credentials for a JWT |
| GET | `/auth/me` | Authenticated | Return the current account |

Example login:

```http
POST /api/auth/login
Content-Type: application/json

{"email":"alex@claimflow.demo","password":"Customer123!"}
```

## Policies

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/policies` | Customer / Admin | List policies visible to the current role |

## Claims

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/claims` | Customer | Submit a claim |
| GET | `/claims` | Customer / Admin | List visible claims; supports `status`, `q`, `page`, `per_page` |
| GET | `/claims/{id}` | Owner / Admin | Retrieve claim details |
| GET | `/claims/{id}/history` | Owner / Admin | Retrieve the audit trail |
| PATCH | `/claims/{id}/status` | Admin | Move a claim through an allowed transition |

Example submission:

```http
POST /api/claims
Authorization: Bearer <token>
Idempotency-Key: 8e4c7f44-claim-submit-01
Content-Type: application/json

{
  "policy_number": "POL-2026-001",
  "incident_date": "2026-12-01",
  "claim_amount": 12500,
  "description": "A damaged side mirror needs replacement after an incident."
}
```

Example status update:

```http
PATCH /api/claims/1/status
Authorization: Bearer <admin-token>
Content-Type: application/json

{"status":"under_review","note":"Initial document review started."}
```

## Status transitions

| Current status | Allowed next status |
|---|---|
| `submitted` | `under_review` |
| `under_review` | `approved`, `rejected` |
| `approved` | `settled` |
| `rejected` | None (terminal) |
| `settled` | None (terminal) |

A rejection requires a reason of at least 10 characters. Invalid transitions return `409 Conflict`.


## AI settlement document extraction

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/claims/{id}/settlement-extraction` | Claim owner / admin | Extract candidate settlement figures from a PDF, image or pasted text |

The endpoint requires `OPENAI_API_KEY` on the backend. For pasted text, send JSON:

```json
{
  "source_name": "insurer-settlement-email.txt",
  "source_text": "Assessed loss: INR 36,400. Depreciation: INR 5,200. Amount transferred: INR 28,900."
}
```

For PDF, send `multipart/form-data` with a `file` field. The MVP accepts selectable-text PDFs up to 4 MB, 10 pages and 30,000 extracted characters, plus PNG/JPG/WebP images up to 4 MB. Scanned-image PDFs are not supported; upload a clear image of the page instead. Images are sent as vision input and the response is marked `source_verification_mode: visual_review`; candidate quote text cannot be locally matched to an image, so the user must visually verify it. Text-based sources are marked `text_match` and quoted amounts are checked against the supplied text. The user must explicitly consent to provider processing in the UI. The source is read in memory and is not stored by ClaimFlow. Requests use Responses API `store: false` to disable response-object storage; this does not override the provider's applicable abuse-monitoring and service data policies. The model returns a strict JSON Schema draft with source quotes and page markers. ClaimFlow verifies that a quoted excerpt exists in the source text and contains the extracted amount, but this is not proof that the model selected the correct line. Values require human confirmation before applying them to the review form. The deterministic audit remains a separate call.

## Policy clause evidence lookup

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/claims/{id}/policy-clause-review` | Claim owner / admin | Retrieve candidate policy passages for the currently entered deduction categories |

This lookup is separate from AI settlement extraction and does **not** require an OpenAI API key. It accepts either:

- JSON with `source_text`, optional `source_name`, and a `deductions` array.
- Multipart form data with a selectable-text `file` PDF and a `deductions` form field containing JSON.

Example JSON request:

```json
{
  "source_name": "motor-policy-wording.txt",
  "source_text": "SECTION I — DEPRECIATION\nDepreciation on replaced parts is subject to the schedule and applicable endorsements.",
  "deductions": [
    {
      "type": "depreciation",
      "reason": "Depreciation applied to replacement parts",
      "policy_clause": ""
    }
  ]
}
```

The PDF path accepts files up to 4 MB and 10 pages, provided the PDF contains selectable text. Pasted / extracted text is limited to 30,000 characters. Scanned PDFs, image uploads and OCR are not supported by this endpoint.

The implementation uses a transparent hybrid **lexical** retrieval pipeline over the supplied text: category / exact phrase matching, a curated motor-policy synonym vocabulary, corpus-local BM25-style term ranking and reciprocal-rank fusion (RRF). It returns up to three primary candidate excerpts per deduction with page numbers (for PDFs), headings, matched terms, detected relationship tags and clause references. It separately surfaces up to three likely context passages for exclusions / limitations, endorsements / add-ons, schedules, definitions, conditions and cross-references.

This is not vector-embedding retrieval or true semantic understanding. No model, external provider, vector database or API key is required. The source is processed in memory and is not saved by ClaimFlow. Context passages are ranked by their detected wording and document order; they are **not guaranteed to be legally or structurally linked** to a primary candidate. The candidate excerpts are not automatically inserted into the settlement audit's policy-clause field.

A missing candidate does not establish that the policy has no applicable clause. Users must review the complete wording, definitions, schedule, add-ons, endorsements, exclusions, conditions and claim facts. The feature does not decide whether a deduction is valid, payable, lawful or covered.

## Saved settlement audit snapshots

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/claims/{id}/settlement-audits` | Claim owner / admin | Recompute and explicitly save a source-document-free audit snapshot |
| GET | `/claims/{id}/settlement-audits?limit=20` | Claim owner / admin | List up to 50 recent saved snapshots |
| DELETE | `/claims/{id}/settlement-audits/{audit_id}` | Snapshot author / admin | Delete a saved snapshot |

The POST body uses the same shape as the settlement audit endpoint, including optional `motor_rule_checks`. The server recomputes the result before saving; it does not trust a client-supplied result object. It persists the normalized inputs, flags, questions and deterministic totals only. It never persists the uploaded PDF or pasted source text. Customers may delete only snapshots they saved; administrators may delete any snapshot for an accessible claim.

## Optional motor rule checks

The settlement audit accepts an optional `motor_rule_checks` object:

```json
{
  "policy_uses_common_part_depreciation_schedule": true,
  "part_replacements": [
    {
      "category": "rubber_plastic_tyres_batteries_airbags",
      "part_amount": "10000",
      "depreciation_applied": "6000"
    }
  ],
  "ctl": {
    "policy_uses_75_percent_test": true,
    "idv": "1000000",
    "repair_retrieval_cost_before_tax": "760000"
  },
  "return_to_invoice_addon": true
}
```

The UI asks the user to confirm that their actual policy/product uses the reference part-depreciation schedule and/or 75% IDV TL/CTL test. The part schedule checks 50% for specified rubber / nylon / plastic parts, tyres / tubes, batteries and airbags; 30% for fibre-glass components; and nil for glass parts. It does not implement the different age/material depreciation rates for other parts or the separate painting-material formula. If Zero Depreciation is selected, the base schedule comparison is suppressed because the endorsement's covered parts, exclusions and limits vary. The 75% check compares the user-entered repair/retrieval cost before taxes with 75% of the policy IDV only after the user confirms that this product uses that criterion. IRDAI's 2024 General Insurance Master Circular says each insurer's Product Management Committee determines and publishes its TL/CTL criteria, so the 75% figure is not universal. RTI selection only creates a wording review prompt after a possible threshold crossing; it never calculates RTI payment or determines total-loss classification.

## Pre-settlement review gate

Administrators cannot transition an approved claim to `settled` without submitting a `settlement_review` object. The API recomputes it using the current claim and policy context. If any `review` or `warning` flags are returned, the request must include `settlement_review_acknowledged: true` and a note of at least 20 characters. The note is retained in claim history as the documented override reason. An informational flag alone does not require acknowledgement. This is a workflow guardrail, not an insurer adjudication or a legal compliance certification.

## Error shape

```json
{
  "error": {
    "code": "validation_error",
    "message": "A human-readable explanation."
  }
}
```

Common HTTP statuses: `400` validation error, `401` missing/invalid authentication, `403` role restriction, `404` missing or inaccessible claim, `409` transition/idempotency conflict, and `503` database operation failure.

## Settlement transparency review

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/api/claims/{id}/settlement-audit` | Claim owner / admin | Reconcile invoice, surveyor assessment, itemised deductions and payout |

Example body:

```json
{
  "garage_invoice": "42500.00",
  "assessed_amount": "36400.00",
  "actual_payout": "28900.00",
  "deductions": [
    {"type":"depreciation","amount":"5200","reason":"Depreciation applied to replacement parts","policy_clause":""},
    {"type":"compulsory_deductible","amount":"1000","reason":"Compulsory deductible","policy_clause":""},
    {"type":"consumables","amount":"1300","reason":"Consumables not admitted","policy_clause":""}
  ],
  "policy_add_ons": ["zero_depreciation"]
}
```

The endpoint is read-only: it does not change claim status or persist submitted settlement figures. It returns deterministic arithmetic checks, review flags and neutral questions. Add-ons are user-reported and must be checked against the policy schedule and wording. A flag is not a coverage decision or a finding of insurer wrongdoing.

Supported deduction types are `depreciation`, `compulsory_deductible`, `voluntary_deductible`, `consumables`, `betterment`, `salvage`, `gst_tax_adjustment`, `idv_pro_rata`, `labour_painting_rate_cap` and `other`. Supported user-reported add-ons are `zero_depreciation`, `consumables_cover` and `engine_protect`.

The audit also compares the invoice with the parent claim amount and the policy amount recorded in ClaimFlow. Those are context checks, not a coverage calculation: the original claim amount may be an estimate, and the policy amount may not be the applicable limit for every repair line. When deductions exceed the assessment, the engine reports an excess-deduction warning and caps the calculated payout at zero rather than rejecting the audit. A zero payout triggers a request for the formal decision and surveyor report; it does not assume the claim was repudiated. A claim not yet marked settled is identified as possibly provisional.

For a salvage line, the user is prompted to request the basis and confirm salvage handling. IRDAI's applicable motor-claims guidance on partial-loss retail claims should be read with the actual circumstances and policy terms. GST/tax, IDV/pro-rata and labour/painting categories generate requests for the item-wise calculation and exact clause; the engine does not decide whether those adjustments are legally or contractually correct.