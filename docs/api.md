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