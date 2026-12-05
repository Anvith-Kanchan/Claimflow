# ClaimFlow

[![CI](https://github.com/Anvith-Kanchan/Claimflow/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Anvith-Kanchan/Claimflow/actions/workflows/ci.yml)

**An evidence-first motor-claim settlement transparency tool built with React, TypeScript and Flask.**

**ClaimFlow Lens** helps a policyholder understand how a motor-claim settlement was calculated. It reconciles the garage invoice, surveyor assessment, itemised deductions and actual insurer payout; retrieves candidate passages from the customer's own policy wording for each entered deduction; and prepares evidence-linked questions to take back to the insurer.

The product is designed around one principle: **make every rupee explainable without pretending that a calculation is a coverage decision.**

> **Portfolio / buildathon demo project.** ClaimFlow is fictional and is not affiliated with ACKO or any insurer. Do not enter real personal, policy or financial information. The seeded accounts and passwords are public demo credentials, not production credentials.

## At a glance

| | |
|---|---|
| Product | ClaimFlow Lens — evidence-to-resolution workflow for motor-claim settlements |
| Frontend | React 19, TypeScript, Vite |
| Backend | Python, Flask, SQLAlchemy |
| Persistence | SQLite locally; PostgreSQL in Docker Compose |
| Policy evidence step | Category-anchored lexical retrieval + RRF; optional local FastEmbed vectors and local cross-encoder reranking of primary/context candidates |
| AI-assisted step | Optional, consent-based settlement-document extraction with source-grounded ambiguous-value handling |
| Calculation step | Deterministic server-side settlement audit using Decimal arithmetic |
| Evidence workflow | Document completeness, suggested invoice/survey line matching and source-referenced clarification dossier |
| Tests | pytest + Hypothesis, SQLite/PostgreSQL CI, TypeScript/Vite production build and Playwright smoke test |

## The core workflow

ClaimFlow connects source evidence, human verification, deterministic settlement checks and an actionable next step to an authenticated claim.

1. **Open a claim.** The customer reviews a claim linked to their account and policy.
2. **Bring the settlement evidence.** Enter figures manually, use a fictional one-click scenario, upload a selectable-text PDF or supported image, or paste an insurer email / SMS.
3. **Extract a settlement draft (optional).** After explicit consent, the configured AI provider proposes the invoice amount, assessment, payout and deductions, with source excerpts where available.
4. **Find policy wording (optional).** The Policy Clause Finder searches the customer's own policy PDF or pasted wording for candidate passages related to each entered deduction. It shows excerpts, page numbers and matched terms, but does not decide coverage.
5. **Verify the source.** Check the extracted settlement figures against the source, visually verify image results, and read each candidate policy passage in the context of the complete schedule, endorsements, definitions and exclusions. Edit every figure before proceeding.
6. **Run the deterministic audit.** The Flask API recalculates the settlement using the submitted figures and current claim / policy context. No language model is used for the arithmetic.
7. **Understand the result.** A rupee waterfall reconciles invoice → surveyor assessment → itemised deductions → calculated payout → actual payout. Flags identify gaps and evidence worth requesting.
8. **Choose what to retain or send.** The user can explicitly save a source-document-free audit snapshot, copy an explanation request, or prepare an escalation pack.
9. **Complete the evidence picture.** Mark which core documents are available, compare invoice and survey line items, and prepare a clarification dossier with user-entered source filenames/pages.
10. **Apply the admin guardrail.** Before an administrator marks an approved claim as settled, the API requires a fresh settlement review. Review / warning findings require explicit acknowledgement and a documented reason.

The review is **evidence-first, not verdict-first**. A flag means “verify this against the policy wording and supporting documents”; it does not mean the insurer is necessarily wrong.

## What the product includes

### Claim management

- Customer and administrator demo experiences.
- JWT authentication and role-based API access.
- Customer claim submission with active-policy ownership, amount, incident-date and coverage validation.
- Claim search, status filtering and pagination.
- Server-enforced claim state transitions.
- Append-only claim history with actor, timestamp and optional note.
- Idempotent claim submission using the Idempotency-Key header.
- Object-level authorization: customers can access only their own claims.
- Light / dark theme toggle with a saved preference and system-theme fallback.

### ClaimFlow Lens: settlement transparency

- Manual entry or one-click fictional scenarios.
- Comparison of garage invoice, surveyor assessment, itemised deductions and actual insurer payout.
- Rupee waterfall, invoice-to-assessment gap, unexplained payout gap and excess-deduction checks.
- Deduction categories for depreciation, compulsory / voluntary deductible, consumables, betterment, salvage, GST / tax adjustment, IDV / pro-rata, labour / painting rate cap and other.
- User-reported policy add-ons: Zero Depreciation, Consumables Cover and Engine Protect.
- Neutral, figure-specific questions to request an item-wise explanation from the insurer.
- Optional, claim-scoped saved review history.
- Escalation preparation with a GRO clarification, Bima Bharosa and Insurance Ombudsman links, plus a nil-payout checklist and indicative reminders.

### Evidence-to-resolution document reader

The reader accepts:
- Selectable-text PDF files up to **4 MB**, **10 pages** and **30,000 extracted characters**.
- PNG, JPG and WebP images up to **4 MB**.
- Pasted insurer email / SMS or other settlement text up to **30,000 characters**.

The extraction response uses a strict JSON Schema draft. For text sources, ClaimFlow checks that each quoted excerpt exists in the supplied text and contains the extracted amount. This validates the quote against the source string; it does **not** prove the model chose the correct financial line. When two or more distinct source-grounded amounts compete for a field, ClaimFlow clears the selected value and presents verified candidates for the user to choose. For images, there is no selectable text layer to match, so the user must compare each proposed value with the preview. The user must explicitly confirm and apply the draft before the audit form is populated.

The project includes three fictional text-document packets for upload-to-audit demonstrations. They combine sample garage, survey, policy and settlement information; all figures and documents are fictional.

**Scanned PDFs are not OCR-processed by this MVP.** Upload a clear page image instead. Multiple page images can be supplied as a single multi-page PDF only when that PDF contains selectable text; otherwise use a supported image of the relevant page.

### Policy Clause Finder

The Policy Clause Finder is separate from AI settlement extraction. Upload a selectable-text policy PDF or paste wording and it searches each deduction using category-anchored phrase matching, curated motor-policy synonyms, corpus-local BM25 ranking and reciprocal-rank fusion (RRF). BM25 and dense similarity may reorder candidates, but cannot make an unrelated generic passage a category match. It returns up to three primary candidate excerpts per deduction with page references, matched terms and detected relationships.

Optional dense retrieval and cross-encoder reranking use FastEmbed models locally. They are disabled by default, require the optional `backend/requirements-ml.txt`, and do not send policy text to a hosted embedding or reranking service. Explicit Clause/Section/Endorsement/Schedule references are resolved only when one unique matching heading exists in the supplied wording. Missing or duplicate targets are reported as unresolved or ambiguous. Other exclusions, endorsements and conditions are shown as contextual leads labelled as unverified relationships, not asserted legal dependencies. The policy source is processed in memory and is not saved by ClaimFlow.

A candidate passage is not proof that a deduction is valid or invalid, and no candidate found does not prove that the policy lacks an applicable provision. The user must read the full wording with the schedule, definitions, add-ons, endorsements, exclusions, conditions and claim facts. Retrieved passages are not automatically inserted into the settlement audit's policy-clause field.

### Evidence-to-resolution workspace

- A claim-scoped checklist for the garage invoice, surveyor/loss assessor report, settlement advice and policy schedule, with optional endorsements, photographs, payment proof and insurer correspondence.
- A one-to-one text-similarity suggestion between garage invoice and surveyor line descriptions, highlighting unmatched and possible-match items for human review.
- A clarification dossier that recomputes the settlement audit server-side and includes user-entered filenames, pages and excerpts. It is a draft only; no message is sent, no documents are attached, and the entered references are not independently authenticated.

The checklist records document presence only. The line-item matcher does not establish equivalent parts, quantities, tax treatment or policy coverage.

### Saved audit snapshots

Saving is optional and requires an explicit user action. The server recomputes the audit before storing it; it does not trust a client-supplied result. A saved snapshot contains normalized figures, deduction descriptions, optional rule inputs and the deterministic result / flags / questions. The uploaded PDF, image and pasted source text are not saved. Users can reopen or delete snapshots; customers can delete only snapshots they created, while administrators can delete snapshots for accessible claims.

### Administrator pre-settlement guard

An administrator cannot move an approved claim to settled by changing the status alone. The request must include the settlement figures for a fresh server-side audit against the current claim and policy context. If the audit returns any review or warning flags, the administrator must acknowledge them and provide a note of at least **20 characters**. The note is written to claim history. Informational flags alone do not require an override note.

This is a workflow control for the demo; it is not an insurer adjudication, fraud decision or legal compliance certification.

## Recommended demo walkthrough

The seeded data is designed to show both the policyholder-facing Lens and the administrator workflow without creating records manually.

### 1. Show the customer experience

1. Start the application using one of the local setup methods below.
2. Sign in using the customer demo account.
3. Open a claim from **My claims** and launch **Settlement Lens** from its claim detail.
4. Try the three one-click fictional scenarios:

| Scenario | What it demonstrates |
|---|---|
| **Zero-Dep depreciation dispute** | A depreciation deduction alongside a user-reported Zero Depreciation add-on; the user is prompted to verify the exact endorsement and deduction basis. |
| **Unexplained ₹1,900 gap** | The sample assessment and itemised deductions calculate to ₹28,900, while the entered actual payout is ₹27,000. The ₹1,900 difference becomes a question to reconcile. |
| **Unexplained nil payout** | A zero actual payout is surfaced for clarification; the tool asks for the formal decision and supporting report rather than assuming the claim was repudiated. |

5. Open the rupee waterfall, review the flags and questions, and generate the insurer clarification / escalation pack.
6. Save the review only when you want a snapshot in that claim's saved review history.

The scenarios are demonstration inputs, not real claim outcomes. Replace every figure and deduction with the actual settlement documents before using a review for any real-world discussion.

### 2. Demonstrate the admin control

1. Sign out and enter the administrator demo account.
2. Open **CLM-DEMO-1003**. It is seeded in the **approved** state specifically for the pre-settlement demonstration.
3. Run Settlement Lens for that claim and return to its claim detail.
4. The **Pre-settlement guardrail** uses the reviewed figures. Try to mark the claim as settled.
5. If the fresh server-side review contains review / warning flags, the UI requires acknowledgement and a reason of at least 20 characters. The API repeats the calculation and records the override note in claim history.

This demonstrates that the control is enforced by the backend, not merely by hiding or disabling a frontend button.

## Demo accounts and seed data

Run the seed command described in the local setup section.

| Role | Email | Password |
|---|---|---|
| Customer | alex@claimflow.demo | Customer123! |
| Admin | admin@claimflow.demo | Admin123! |

- Sample policy: **POL-2026-001**, comprehensive motor, with a ₹5,00,000 coverage amount.
- **CLM-DEMO-1001**: fictional rear-bumper claim in submitted state.
- **CLM-DEMO-1002**: fictional windshield claim in under-review state.
- **CLM-DEMO-1003**: fictional front-bumper / headlamp claim in approved state for the pre-settlement gate demo.

The seed command is idempotent: it creates missing demo records without resetting existing data. Schema creation and upgrades are handled by Flask-Migrate/Alembic. Run the migration before seeding.

## Tech stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React 19, TypeScript, Vite | Responsive claim dashboard and Lens workflow |
| UI | Custom CSS, Lucide icons | Lightweight interface and visual feedback |
| Backend | Python, Flask | REST API and application factory |
| ORM | Flask-SQLAlchemy | Models, relationships and persistence |
| Authentication | Flask-JWT-Extended | Bearer-token authentication |
| Database | SQLite locally, PostgreSQL 17 in Compose | Relational claim and audit data |
| AI extraction | OpenAI Responses API, strict JSON Schema | Candidate extraction only; no settlement decision |
| PDF parsing | pypdf | Selectable-text PDF extraction |
| Tests | pytest, Hypothesis, Playwright | API, property, integration and browser smoke tests |
| Retrieval ML (optional) | FastEmbed | Local dense embeddings and cross-encoder reranking; disabled by default |
| Database migrations | Flask-Migrate / Alembic | Versioned SQLite/PostgreSQL schema changes |
| Rate limiting | Flask-Limiter + Redis | Shared per-client endpoint limits in deployment |
| Runtime | Gunicorn, Nginx, Docker Compose, Redis | Demo/staging deployment with optional Caddy HTTPS |

## Architecture

ClaimFlow is intentionally a **modular monolith**. One Flask API owns authentication, claim lifecycle, settlement checks and persistence. The domain is split into users, policies, claims, claim history, idempotency records and saved settlement audit records. Splitting this small application into microservices would add operational complexity without a demonstrated need.

High-level request path:

~~~mermaid
flowchart TD
    C[Customer or Admin] --> W[React + TypeScript]
    W -->|JWT| A[Flask REST API]
    A --> AU[Authentication and authorization]
    A --> CL[Claims and workflow rules]
    CL --> DB[(SQLite / PostgreSQL)]
    W -->|PDF, image or pasted text with consent| EX[AI extraction proposal]
    EX --> HV[Human verifies and confirms draft]
    HV --> DA[Deterministic Decimal audit]
    DA --> R[Waterfall, flags and questions]
    DA -->|Explicit save only| SA[Saved audit snapshot]
    SA --> DB
    CL --> H[Append-only claim history]
    H --> DB
~~~

Key engineering decisions:

- **The API owns authorization.** Customer ownership and current database roles are checked by the backend; frontend visibility is not treated as a security boundary.
- **Money is calculated deterministically.** Settlement figures are normalized and evaluated using Python Decimal arithmetic rather than floating-point calculations or an LLM response.
- **Retries are safe.** Claim creation uses a client idempotency key and a canonical request hash. Reusing the same key with a different payload returns a conflict.
- **Transitions are guarded.** Claim status updates follow an explicit state machine and use conditional updates to prevent two concurrent reviewers from both applying a transition from the same previous state.
- **Settlement review is claim-scoped.** Audit calls use the claim's current policy and status context; saved snapshots are recomputed server-side.
- **AI does not decide the outcome.** Extraction proposes candidate values; the person verifies the source and confirms the draft; deterministic business logic performs the arithmetic.
- **Compose seeding is one-shot.** The seed service completes before the API starts, avoiding demo-data seeding from every API replica.

See [docs/architecture.md](docs/architecture.md) for the architecture notes and [docs/api.md](docs/api.md) for the API reference.

## Run locally

### Prerequisites

- Python 3.10 or newer (Python 3.12 / 3.13 recommended).
- Node.js 22.12 or newer and npm.
- Git and a terminal.
- An OpenAI API key only if you want to use AI document extraction. Manual entry and all three one-click audit scenarios work without it.

### 1. Start the backend

Run commands from the repository root unless the snippet changes directory.

Optionally create a local backend environment file:

~~~bash
# macOS / Linux
cp backend/.env.example backend/.env

# Windows PowerShell
Copy-Item backend/.env.example backend/.env
~~~

Then create and activate the virtual environment:

~~~bash
cd backend
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
~~~

If PowerShell blocks script activation, run this in that terminal and retry activation:

~~~powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
~~~

Install dependencies, seed the demo data and start the API:

~~~bash
python -m pip install --upgrade pip
pip install -r requirements.txt
flask --app run db upgrade
python -m app.seed
python run.py
~~~

The API is available at http://localhost:5000. Check http://localhost:5000/api/health for liveness and http://localhost:5000/api/ready for database readiness. Claim incident dates use APP_TIMEZONE, which defaults to Asia/Kolkata. Local development uses in-memory rate-limit storage; production must use shared Redis storage.

### 2. Start the frontend

Open a second terminal from the repository root:

~~~bash
cd frontend
npm ci
npm run dev
~~~

Open http://localhost:5173. Vite proxies /api requests to the local Flask API.

### 3. Enable optional AI extraction

Add the following to **backend/.env** for local development:

~~~dotenv
OPENAI_API_KEY=your-backend-only-api-key
OPENAI_MODEL=gpt-5.6
~~~

Restart the Flask API after changing the file. Keep the key on the backend; never put it in Vite or frontend environment variables.

For Docker Compose, put these values in a repository-root **.env** file because Compose reads that file for environment substitution. The root .env.example documents the database and signing-secret variables; add OPENAI_API_KEY and OPENAI_MODEL there only when using the optional extractor.

The source is sent to the configured AI provider only after the user consents in the UI. ClaimFlow reads the upload in memory and does not save the source file or pasted text. Requests use Responses API store=false to disable response-object storage. This does not override the provider's applicable service terms or abuse-monitoring controls. Redact unnecessary personal details before submitting a document.

### 4. Enable optional local policy embeddings and reranking

The lexical path works without optional ML dependencies. To enable local dense retrieval and cross-encoder reranking, run from the **repository root**:

~~~bash
cd backend
pip install -r requirements-ml.txt
~~~

Then add the following to **backend/.env**:

~~~dotenv
CLAIMFLOW_EMBEDDINGS_ENABLED=true
CLAIMFLOW_RERANKER_ENABLED=true
~~~

The default BGE and cross-encoder model artefacts are downloaded to a local cache on first use. Model downloads need network access once; policy queries and inference then run locally. Keep the flags disabled on CPU-constrained hosts until you have warmed the model cache and measured latency. The returned dense similarity is a ranking signal, not a confidence score or coverage probability.

### Local setup notes

- The default local database is SQLite at the backend instance's configured database path.
- Manual entry, fictional Lens scenarios and the claims workflow do not require an AI key.
- The local seed command creates missing records but does not reset an existing database.
- After installing dependencies and before seeding, run `flask --app run db upgrade` from the **backend** directory.
- If you need a clean demo database, stop the backend and remove the local SQLite database file only after confirming that it contains no data you need.

## Run with Docker Compose

From the repository root:

~~~bash
docker compose up --build
~~~

Open http://localhost:8080.

Compose starts:
1. PostgreSQL 17 and Redis 7.
2. A one-shot migration + seed service after PostgreSQL and Redis are healthy.
3. The Flask / Gunicorn API after seeding completes.
4. The Nginx-served frontend.
5. Optional Caddy HTTPS termination when the production profile is enabled.

The PostgreSQL data is stored in the named Docker volume. To stop the services, use:

~~~bash
docker compose down
~~~

To also delete the local demo database volume and reset the Docker demo data, use the following only when you are sure you do not need that data:

~~~bash
docker compose down -v
~~~

### Production-like Compose configuration

Set APP_ENV=production and strong, distinct values for SECRET_KEY, JWT_SECRET_KEY and POSTGRES_PASSWORD in the repository-root .env file. The application requires both signing secrets to be at least 32 characters and different from each other in production mode, and requires shared Redis-backed rate-limit storage. Browser sessions use HttpOnly Secure cookies with CSRF protection; the production login response does not expose the JWT in JSON. Set CORS_ORIGINS to the public HTTPS origin and TRUSTED_PROXY_HOPS to the actual trusted proxy chain. Never reuse the committed local Compose defaults in a public deployment. Do not expose the seeded demo accounts or public demo passwords in a real deployment.

## Policy-specific checks and important limitations

The Lens includes narrow, opt-in reference checks. They are not universal rules and are run only when the user confirms that their own policy wording uses the relevant provision.

### Part-depreciation reference check

The optional reference schedule checks:
- **50%** for specified rubber / nylon / plastic parts, tyres / tubes, batteries and airbags.
- **30%** for fibre-glass components.
- **0%** for glass parts.

This is not a full motor-policy depreciation calculator. It does not implement every age / material depreciation rate or a separate painting-material formula. The base schedule comparison is suppressed when Zero Depreciation is selected because endorsement coverage, exclusions and limits vary by wording.

### Total Loss / Constructive Total Loss reference check

The optional 75% IDV check compares the user-entered repair plus retrieval estimate before taxes with 75% of the policy IDV. It is available only after the user confirms that the specific product's wording uses that threshold. It is not assumed to be universal; insurers set and publish their own TL / CTL criteria.

### Return to Invoice

Selecting RTI creates a prompt to review the endorsement where relevant. ClaimFlow does not calculate an RTI entitlement, decide that a claim is a total loss, or determine whether the endorsement applies.

### What the audit does not decide

- Whether a deduction is legally or contractually valid.
- Whether an insurer has breached a policy or regulation.
- Whether a claim should be approved, rejected or repudiated.
- Whether a part, repair, labour item, GST amount or add-on is covered.
- Whether a policy clause applies without reviewing the actual policy schedule and wording.

For example, GST / tax, IDV / pro-rata, salvage and labour / painting rate-cap flags ask for an item-wise calculation and exact clause. A zero payout triggers a request for the formal decision and surveyor report; it does not assume repudiation. An audit flag is a prompt for human verification, not proof of wrongdoing.

## Grievance preparation

The escalation pack can prepare:
- A neutral request for an item-wise written explanation addressed to the insurer's Grievance Redressal Officer (GRO).
- Links to IRDAI Bima Bharosa and the Insurance Ombudsman process.
- A nil-payout checklist and indicative date reminders.
- Copy, email and print-to-PDF options.

This is preparation only. ClaimFlow does not send or file a complaint, determine legal eligibility, act as legal advice or replace checking the latest official process and applicable deadlines.

## Run tests and build

### Backend tests

From the repository root:

~~~bash
cd backend
python -m pip install -r requirements-dev.txt
pytest -q
~~~

The test suite covers authentication, claim creation and validation, ownership / role boundaries, idempotent submissions, status transitions, settlement arithmetic and deduction checks, optional motor-rule checks, document extraction validation and source evidence handling, saved snapshot permissions, and pre-settlement review requirements.

### Frontend production build

From the repository root:

~~~bash
cd frontend
npm ci
npm run build
~~~

### Continuous integration

GitHub Actions runs on pushes and pull requests targeting main. It installs the backend test dependencies and runs pytest with Python 3.13, then runs npm ci and the frontend production build with Node.js 22.

Workflow: [GitHub Actions — CI](https://github.com/Anvith-Kanchan/Claimflow/actions/workflows/ci.yml).

## Claim lifecycle

~~~text
submitted -> under_review -> approved -> settled
                          \-> rejected
~~~

The API owns the transition rules. A customer cannot approve their own claim. A rejected or settled claim is terminal in this demo workflow. Rejection requires a reason of at least 10 characters, which is stored in claim history. Moving an approved claim to settled additionally requires the pre-settlement review described above.

## API at a glance

Base URL in local development: http://localhost:5000/api

Browser clients use the HttpOnly access-token cookie and send the double-submit CSRF header for unsafe requests. Scripts and integration clients may use an Authorization: Bearer access-token header.

| Method | Endpoint | Access | Description |
|---|---|---|---|
| GET | /health | Public | API liveness |
| GET | /ready | Public | Database readiness |
| POST | /auth/login | Public | Create cookie session (development may also return JWT) |
| GET | /auth/me | Authenticated | Get the current account |
| POST | /auth/logout | Authenticated | Clear session cookies |
| GET | /policies | Customer / Admin | List visible policies |
| POST | /claims | Customer | Submit a claim |
| GET | /claims | Authenticated | List visible claims; supports status, q, page and per_page |
| GET | /claims/{id} | Owner / Admin | Get claim details |
| GET | /claims/{id}/history | Owner / Admin | Get the activity trail |
| POST | /claims/{id}/settlement-audit | Owner / Admin | Reconcile settlement figures and surface evidence questions |
| POST | /claims/{id}/settlement-extraction | Owner / Admin | Extract a candidate draft from PDF / image / pasted text; AI key required |
| POST | /claims/{id}/policy-clause-review | Owner / Admin | Find category-anchored candidate passages; optional local embeddings |
| POST | /claims/{id}/document-completeness | Owner / Admin | Check core/supporting evidence presence |
| POST | /claims/{id}/line-item-comparison | Owner / Admin | Suggest one-to-one invoice/survey line matches |
| POST | /claims/{id}/escalation-dossier | Owner / Admin | Recompute audit and prepare a source-referenced clarification draft |
| POST / GET / DELETE | /claims/{id}/settlement-audits | Owner / Admin | Explicitly save, list or delete audit snapshots |
| PATCH | /claims/{id}/status | Admin | Apply an allowed status transition; settlement has an additional review gate |

Full request / response shapes, limits and error codes are documented in [docs/api.md](docs/api.md).

## Security, privacy and deployment boundaries

A demo/staging deployment runbook is available in [docs/deployment.md](docs/deployment.md). It includes an optional Caddy HTTPS reverse proxy profile for a single-host Docker Compose deployment. This is not a production certification; read the demo-account and data warnings before sharing a public URL.

ClaimFlow has deliberate demo safeguards, but it is not production-ready:

- Production startup validates that SECRET_KEY and JWT_SECRET_KEY are present, strong and distinct.
- The backend runs behind Gunicorn in Docker; the frontend is served by Nginx with security headers.
- Customers cannot read another customer's claim; inaccessible claims return 404.
- The application checks the current database role for privileged actions.
- Uploaded source documents and pasted text are processed for extraction but are not persisted by ClaimFlow.
- Saved review snapshots retain structured settlement figures and outputs only, not source documents.
- Browser sessions use HttpOnly JWT cookies, SameSite=Lax, Secure cookies in production and double-submit CSRF protection for unsafe requests. Bearer authorization remains supported for scripts and test clients; local development may return a bearer token, while production omits the JWT from JSON. Refresh-token rotation/revocation is not implemented yet.
- Shared Redis-backed rate limiting, request IDs, basic request timing/status logs, health/readiness checks and Alembic migrations are implemented. Production still needs malware-scanned uploads, formal retention/privacy operations, immutable audit retention, account recovery, tested backups/restores, alerting, threat modelling and deployment-specific security review.

Do not deploy the public demo credentials or local secret defaults to a public environment.

## Known limitations and next steps

This is a portfolio / buildathon MVP, not a live insurance platform. Deliberate next steps include:

- Add refresh-token rotation/revocation, account recovery and session/device management, followed by independent authentication review.
- Expand the Playwright smoke test into full customer/admin journeys, including extraction, policy lookup, evidence matching and the settlement guard.
- Add malware-scanned/quarantined file handling before accepting real policyholder documents.
- Add metrics, dashboards, alerting, tested backup/restore procedures and stronger audit-retention guarantees.
- Expand policy-specific calculations only when backed by exact policy wording and tests.
- Add deployment-specific security review and privacy controls before handling real policyholder information.
- Expand the synthetic regression fixtures into an expert-labelled set of redacted/licensed real policy passages before claiming retrieval quality or semantic accuracy.
- Run the five-session usability protocol with real motor-claim experience. No external user sessions or impact measures are claimed yet.

## Repository map

~~~text
.
├── backend/
│   ├── app/
│   │   ├── document_extraction.py   # Consent-based extraction and evidence validation
│   │   ├── evidence_intelligence.py # Completeness, line matching and dossier drafts
│   │   ├── models.py                # Users, policies, claims and audit records
│   │   ├── policy_clause_review.py  # Category-anchored lexical + optional local dense retrieval
│   │   ├── routes.py                # Auth, claim and settlement API
│   │   ├── seed.py                  # Fictional demo users and claims
│   │   └── settlement_audit.py      # Deterministic settlement calculations
│   ├── migrations/                  # Alembic schema history
│   ├── scripts/                     # Retrieval evaluation utility
│   ├── tests/                       # API, property, PostgreSQL and browser tests
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── requirements-ml.txt
│   └── requirements-e2e.txt
├── frontend/
│   └── src/
│       ├── App.tsx
│       ├── SettlementAuditLauncher.tsx
│       ├── SettlementDocumentExtractor.tsx
│       ├── PolicyClauseFinder.tsx
│       └── EscalationPack.tsx
├── docs/
│   ├── evaluation/
│   │   └── policy-retrieval-regression.json
│   ├── api.md
│   ├── architecture.md
│   ├── industry-problem.md
│   ├── demo-and-validation.md
│   ├── deployment.md
│   └── user-validation-worksheet.md
├── Caddyfile
├── docker-compose.yml
└── README.md

## License

MIT. See [LICENSE](LICENSE).
