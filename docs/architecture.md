# Architecture notes

ClaimFlow is intentionally a modular monolith. The event-sized product has one API process and one relational database; domain boundaries are kept explicit so individual modules can be extracted later if scale or team ownership justifies it.

## Request path

```mermaid
flowchart TD
    C[Customer or Admin] --> W[React + TypeScript dashboard]
    W -->|JWT bearer token| A[Flask REST API]
    A --> AU[Authentication and role checks]
    A --> CL[Claims domain service]
    CL --> VA[Validation and transition rules]
    VA --> DB[(PostgreSQL / SQLite)]
    W -->|PDF, image or pasted text, consented| EX[AI extraction proposal]
    W -->|Policy PDF or pasted wording| PC[Hybrid lexical retrieval + RRF]
    PC --> CT[Related exclusions, endorsements, definitions and conditions]
    PC --> UI[Ranked candidate excerpts for human review]
    EX --> HV[Human confirms extracted fields]
    HV --> DA[Deterministic Decimal settlement audit]
    DA --> UI[Evidence flags and clarification pack]
    DA -->|Explicit save only| SA[Saved audit snapshot]
    SA --> DB
    CL --> AH[Append-only claim history]
    AH --> DB
```

## Domain entities

- **User**: account identity and role (`customer` or `admin`).
- **Policy**: belongs to a customer and defines the maximum covered amount.
- **Claim**: belongs to one customer and one policy; stores amount, incident date, description and current status.
- **ClaimHistory**: records every status transition, actor, note and timestamp.
- **IdempotencyRecord**: scopes a client-supplied idempotency key to a user and request hash, preventing accidental duplicate submissions.
- **SettlementAuditRecord**: stores only explicitly saved normalized figures, policy checks and deterministic review results; source documents and pasted source text are not stored.

## Claim lifecycle

```mermaid
stateDiagram-v2
    [*] --> submitted
    submitted --> under_review
    under_review --> approved
    under_review --> rejected
    approved --> settled
    rejected --> [*]
    settled --> [*]
```

Transitions are enforced on the server. Customers can create and read their own claims. Administrators can read all claims and perform allowed status transitions. Customer access to another customer's claim is intentionally reported as `404` to avoid confirming that the resource exists.

## Reliability and security decisions

- Validate policy ownership and active status before claim creation.
- Reject non-positive amounts, future incident dates and claims above policy coverage.
- Require a rejection reason and persist it in the audit history.
- Require a server-recomputed settlement review before the admin can mark an approved claim as settled; flagged findings require a documented override.
- Use a unique `(user_id, key)` constraint for idempotency; reject reuse of a key with a different payload.
- Apply role checks against the current database user and object-level ownership checks in the API, not only in the UI.
- Use conditional status updates so concurrent reviewers cannot both transition from the same previous state.
- Run demo seeding as a one-shot Compose service, not in every API replica.
- Keep secrets in environment variables; the committed defaults are for local demo use only.
- The demo stores its JWT in browser local storage for simplicity; production should use secure HttpOnly/SameSite cookies or a backend-for-frontend pattern.
- Use SQL indexes for customer chronology, status queues and claim-number lookups.

## Production hardening opportunities

This repository is a learning/demo application, not an insurance production system. A production deployment would need managed secrets, short-lived access tokens with refresh/revocation, rate limiting, stronger audit retention, migrations, structured observability, malware-scanned document uploads, privacy controls, idempotency-key expiry, database backups, threat modelling and deployment-specific security headers.

## ClaimFlow Lens: evidence-to-resolution workflow

The Lens remains claim-scoped and uses the same authenticated claim detail as the original workflow. Its optional extraction module reads selectable-text PDFs, PNG/JPG/WebP images or pasted insurer messages in memory, sends the text to the configured AI provider only after user consent, and requests strict JSON Schema output with Responses API storage disabled. Text-PDF and pasted-text candidates carry a source excerpt and page marker; a local check verifies the excerpt exists in the supplied text and contains the proposed amount. Image candidates require explicit visual verification because no local text layer is available. Neither check proves the model selected the right financial line. The user explicitly confirms and applies the draft before the audit endpoint receives it.

The optional Policy Clause Finder accepts selectable-text policy PDFs or pasted wording and performs local keyword retrieval against each entered deduction category and reason. It returns candidate excerpts, detected headings, matched terms and PDF page numbers. It does not use an AI provider, embeddings or external policy database; it does not persist the source or infer coverage. A missing candidate is not proof that a policy clause is absent. This retrieval step is separate from the deterministic financial audit and does not automatically populate a clause reference.

The business calculation stays in `backend/app/settlement_audit.py` and uses `Decimal` arithmetic. It does not call an LLM and does not decide policy coverage. Optional part depreciation and TL/CTL checks run only after the user confirms that their policy wording uses the relevant schedule or threshold. RTI is a follow-up prompt only. Three one-click, fictional figure presets support the demo without requiring a document or API key.

A completed audit is not persisted automatically. The user may explicitly save a snapshot; the server recomputes the result and stores only normalized amounts, deduction descriptions, optional rule inputs, flags and questions. Uploaded documents and pasted source text are never stored. Claim owners may list and delete their own snapshots; administrators may review them. Administrators must submit a fresh server-rechecked review before transitioning an approved claim to settled; review/warning flags require acknowledgement and a reason retained in claim history.

The clarification and escalation pack prepares an insurer GRO email and links to Bima Bharosa and the Insurance Ombudsman. It does not file a complaint, decide eligibility or replace current official guidance.