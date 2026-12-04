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
    CL --> AH[Append-only claim history]
    AH --> DB
```

## Domain entities

- **User**: account identity and role (`customer` or `admin`).
- **Policy**: belongs to a customer and defines the maximum covered amount.
- **Claim**: belongs to one customer and one policy; stores amount, incident date, description and current status.
- **ClaimHistory**: records every status transition, actor, note and timestamp.
- **IdempotencyRecord**: scopes a client-supplied idempotency key to a user and request hash, preventing accidental duplicate submissions.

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
- Use a unique `(user_id, key)` constraint for idempotency; reject reuse of a key with a different payload.
- Apply role checks and object-level ownership checks in the API, not only in the UI.
- Keep secrets in environment variables; the committed defaults are for local demo use only.
- The demo stores its JWT in browser local storage for simplicity; production should use secure HttpOnly/SameSite cookies or a backend-for-frontend pattern.
- Use SQL indexes for customer chronology, status queues and claim-number lookups.

## Production hardening opportunities

This repository is a learning/demo application, not an insurance production system. A production deployment would need managed secrets, short-lived access tokens with refresh/revocation, rate limiting, stronger audit retention, migrations, structured observability, malware-scanned document uploads, privacy controls, idempotency-key expiry, database backups, threat modelling and deployment-specific security headers.
