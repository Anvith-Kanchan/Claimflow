# ClaimFlow

**An evidence-first motor-claim settlement transparency tool built with React, TypeScript and Flask.**

**ClaimFlow Lens** is an evidence-first motor-claim settlement review for policyholders. It compares the garage invoice, surveyor assessment, itemised deductions and actual insurer payout, then surfaces arithmetic gaps and missing explanations to verify against the policy wording. The surrounding claim workflow keeps every review attached to an authenticated claim.

> **Portfolio/demo project.** ClaimFlow is fictional and is not affiliated with ACKO or any insurer. Do not enter real personal, policy or financial information. The seeded accounts and passwords are public demo credentials, not production credentials.

## ClaimFlow Lens: make every rupee explainable

ClaimFlow Lens is the hero workflow: upload a garage invoice / settlement PDF or image, or paste an insurer email, inspect AI-extracted source quotes, confirm the draft and run deterministic settlement checks. Three fictional one-click sample cases are available for demos and immediately run the deterministic audit without typing. The AI reader also includes three fictional text document packets (garage invoice, survey assessment, policy schedule and settlement advice) for upload-to-audit demonstrations. Results include a rupee flow, policy-dependent review flags, a neutral insurer clarification, an escalation pack and an optional saved snapshot.

**Important limits:** extraction reads selectable-text PDFs plus PNG/JPG/WebP images; scanned-image PDFs must be uploaded as page images. Image quotes cannot be locally matched to a text layer, so the user must visually verify every value. Policy-clause verification is not included. AI values remain drafts and are applied only after human confirmation. Saved audit snapshots are opt-in and store figures / outputs—not original PDFs or pasted source text. The optional 50% / 30% / nil part-depreciation schedule and 75% IDV TL/CTL check are enabled only after the user confirms that their specific policy wording uses those rules. RTI wording varies; ClaimFlow does not calculate an entitlement or decide coverage. A flag means “verify and ask for evidence”, not “the insurer is wrong”. See [`docs/industry-problem.md`](docs/industry-problem.md) for the public evidence behind the pivot and its roadmap.
## What it includes

- Customer and administrator demo experiences.
- JWT authentication and role-based API access.
- Customer claim submission with policy ownership and coverage validation.
- Claim search, status filtering and pagination.
- Explicit claim state transitions enforced by the backend.
- Append-only claim history with actor, timestamp and optional note.
- Idempotent claim submission using the `Idempotency-Key` header.
- Object-level authorization: customers can only read claims they own.
- Unit and API integration tests for validation, workflow, idempotency and access control.
- Light/dark mode toggle with a saved preference and system-theme fallback.
- A Docker Compose setup with PostgreSQL, Flask/Gunicorn and an Nginx-served frontend.
- GitHub Actions CI for backend tests and frontend production builds.

## Preview

The dashboard is designed as a clean operations workspace with a claims register, status indicators, customer details, an activity timeline and an administrator review panel. The application is responsive and includes seeded customer and administrator views.

## Tech stack

| Layer | Technology | Why |
|---|---|---|
| Frontend | React + TypeScript + Vite | Typed components and quick local development |
| UI | Custom CSS + Lucide icons | Lightweight responsive dashboard without a large UI framework |
| Backend | Python + Flask | Small, explicit REST API and application factory |
| ORM | Flask-SQLAlchemy | Relational models and constraints |
| Authentication | Flask-JWT-Extended | Bearer-token authentication and role claims |
| Database | SQLite locally; PostgreSQL in Docker | Easy setup with a production-oriented relational option |
| Tests | pytest | API and business-rule regression tests |
| Runtime | Gunicorn + Nginx + Docker Compose | Production-style process and reverse-proxy setup |

## Architecture

ClaimFlow is intentionally a **modular monolith**. One API owns the claim lifecycle and persists state in a relational database. The domain is split into users, policies, claims, claim history and idempotency records. Microservices would add operational complexity without helping this small application.

See [`docs/architecture.md`](docs/architecture.md) for the entity model, request path, workflow diagram and production-hardening notes. See [`docs/api.md`](docs/api.md) for the endpoint reference.

## Run locally

### Prerequisites

- Python 3.10 or newer (Python 3.12/3.13 recommended).
- Node.js 22.12 or newer and npm.
- A terminal.

### 1. Start the backend

From the repository root, optionally create the backend environment file before entering the backend folder:

```bash
# macOS / Linux
cp backend/.env.example backend/.env

# Windows PowerShell
Copy-Item backend/.env.example backend/.env

cd backend
python -m venv .venv
```

Activate the environment:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

When using the optional environment file, edit it and set different strong values for both secrets. The local demo defaults are not suitable for a public deployment.

Install dependencies and initialise demo data:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m app.seed
```

Start the API:

```bash
python run.py
```

The API is available at `http://localhost:5000`. A health check is available at `http://localhost:5000/api/health`. Claim incident dates are validated in `APP_TIMEZONE` (default: `Asia/Kolkata`) so the browser and API agree around midnight IST.

### 2. Start the frontend

Open a second terminal from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to the local Flask API.

### Optional AI document extraction

To enable the document reader, add an OpenAI API key to `backend/.env`:

```dotenv
OPENAI_API_KEY=your-backend-only-api-key
OPENAI_MODEL=gpt-5.6
```

For local development, this belongs in `backend/.env`. For Docker Compose, put the same variables in the repository-root `.env` file because Compose reads that file for environment substitution. Restart the Flask API after changing the environment file. Keep the key on the backend; never put it in Vite / frontend environment variables. The reader accepts selectable-text PDFs (up to 4 MB and 10 pages), PNG/JPG/WebP images (up to 4 MB), or pasted insurer email/SMS text. Scanned PDFs without selectable text are not supported; upload a clear image of a page instead. Image values are marked for visual verification because there is no local text layer for quote matching. The source is sent to the configured AI provider for extraction, but ClaimFlow does not save the uploaded source. Responses API response-object storage is disabled with `store=False`; the provider's applicable service terms and abuse-monitoring controls still apply. Redact unnecessary personal details first. Each extracted figure is a proposal, not evidence of correctness: text-source quotes are matched against the supplied text, image suggestions must be visually checked, and the user must confirm the draft before running the arithmetic engine. Manual entry and fictional demo scenarios work without an API key.

### Demo accounts

| Role | Email | Password |
|---|---|---|
| Customer | `alex@claimflow.demo` | `Customer123!` |
| Admin | `admin@claimflow.demo` | `Admin123!` |

Sample policy: `POL-2026-001` with a ₹5,00,000 coverage limit.

The demo seeds three fictional claims. `CLM-DEMO-1003` is already approved so the admin can open it and demonstrate the pre-settlement guardrail without first changing statuses. All seeded values are fictional.

The seed command is idempotent: it creates missing demo records without resetting existing data.

## Run with Docker Compose

From the repository root:

```bash
docker compose up --build
```

Open `http://localhost:8080`. Compose starts PostgreSQL, runs a one-shot `seed` service, then starts the API and Nginx frontend. Seeding is separate from API startup so scaling API containers does not run the demo seed concurrently.

For a production-like deployment, set `APP_ENV=production` and strong, distinct values (at least 32 characters) for `SECRET_KEY`, `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` in a root `.env` file. The API refuses to start in production mode if either signing secret is missing, weak or identical. Never reuse the local Compose defaults in a public deployment.

## Saved reviews and policy-specific checks

After reviewing the arithmetic, the user can explicitly save a snapshot against the claim. The snapshot includes the entered amounts, deduction descriptions, enabled rule checks and deterministic result; the original uploaded PDF / pasted source is not stored. Users can reopen or delete snapshots. The local seed command runs `db.create_all()`, which creates the additional snapshot table in an existing local database; a production deployment should use a managed migration before release.

The optional part-depreciation check compares one entered replacement-part value and depreciation amount with the referenced 50% (specified rubber / nylon / plastic, tyres / tubes, batteries and airbags), 30% (fibre-glass) and nil (glass) rates. It is available only after the user confirms their own policy wording uses that schedule and is suppressed when Zero Depreciation is selected. The optional 75% TL/CTL check compares entered repair + retrieval estimate before taxes with the policy-schedule IDV only after the user confirms that this product uses that threshold. IRDAI's 2024 General Insurance Master Circular requires insurers to set and publish their own TL/CTL criteria, so 75% is not assumed to be universal. RTI prompts for endorsement review but never estimates an RTI payment.

## Grievance preparation

The escalation pack prepares a clarification for the insurer's Grievance Redressal Officer (GRO), links to IRDAI Bima Bharosa, and summarises the Insurance Ombudsman prerequisites. The current user journey is preparation only: ClaimFlow does not file a complaint, decide legal eligibility or replace checking the latest official process. Review the official sources linked inside the pack before submitting.

## Run tests

From the repository root:

```bash
cd backend

python -m pip install -r requirements-dev.txt
pytest -q
```

The test suite covers:

- Successful and unsuccessful authentication.
- Customer claim creation and generated history.
- Positive amount, incident-date and coverage validation.
- Policy ownership checks.
- Idempotent retries and key/payload conflicts.
- Cross-customer claim access prevention.
- Customer/admin role boundaries.
- Valid and invalid status transitions.
- Mandatory rejection reasons and audit history.

Build the frontend:

```bash
cd frontend
npm ci
npm run build
```

## Claim lifecycle

```text
submitted -> under_review -> approved -> settled
                          \-> rejected
```

The API owns the transition rules. A customer cannot approve their own claim. A rejected or settled claim is terminal in this demo workflow. Rejection requires a reason, which is stored in the claim history.

## API at a glance

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `POST` | `/api/auth/login` | Public | Sign in and receive a JWT |
| `GET` | `/api/auth/me` | Authenticated | Get the current account |
| `GET` | `/api/policies` | Authenticated | List visible policies |
| `POST` | `/api/claims` | Customer | Submit a claim |
| `GET` | `/api/claims` | Authenticated | List visible claims; supports filters and pagination |
| `GET` | `/api/claims/{id}` | Owner/Admin | Get claim details |
| `GET` | `/api/claims/{id}/history` | Owner/Admin | Get the activity trail |
| `POST` | `/api/claims/{id}/settlement-audit` | Owner/Admin | Reconcile settlement figures and surface evidence questions |
| `POST` | `/api/claims/{id}/settlement-extraction` | Owner/Admin | Extract a candidate draft from PDF / image / pasted text (AI key required) |
| `POST` / `GET` / `DELETE` | `/api/claims/{id}/settlement-audits` | Owner/Admin | Explicitly save, list or delete audit snapshots |
| `PATCH` | `/api/claims/{id}/status` | Admin | Apply an allowed status transition |

Full request and response details are in [`docs/api.md`](docs/api.md).

## Engineering decisions worth discussing

1. **Authorization lives in the API.** The frontend hides admin controls for customers, but every privileged operation is independently checked by the backend. Customer access to another customer's claim returns `404` rather than confirming that the claim exists.
2. **Business rules are explicit.** A claim must belong to an active policy owned by the customer, have a positive amount, not exceed coverage and have a valid incident date.
3. **Retries do not create duplicate claims.** The client supplies an idempotency key. The API stores a canonical request hash and enforces uniqueness per user. Reusing the key with a different payload returns `409 Conflict`.
4. **Status changes are auditable.** Every transition records the previous and next state, actor, timestamp and optional note in a separate history table.
5. **Keep the deployment proportional.** A modular monolith is the simplest architecture that meets this project's requirements. Future scale can be addressed with measured bottleneck analysis, not premature service splitting.

## Known limitations and next steps

This is a portfolio MVP, not a production insurance platform. Deliberate next steps include:

- Add database migrations with Flask-Migrate/Alembic.
- Move browser authentication to secure HttpOnly/SameSite cookies or a backend-for-frontend, then add refresh-token rotation, token revocation and rate limiting.
- Continue hardening concurrent workflows and add transaction-level concurrency tests.
- Add secure document upload with file type checks, size limits and malware scanning.
- Add structured logs, correlation IDs, metrics and audit retention policies.
- Add stronger field-level permissions, privacy controls and automated security tests.
- Add end-to-end browser tests and a deployed demo with managed secrets.

## License

MIT. See [`LICENSE`](LICENSE).
