# Deployment runbook (demo/staging)

ClaimFlow is a portfolio prototype, not a production insurance platform. This guide describes a single-host Docker Compose deployment with HTTPS termination. It is not a managed, zero-ops hosting service. Do not use real policyholder documents or financial data.

## Topology

- Caddy terminates HTTPS and proxies to the frontend Nginx container.
- Nginx serves the React build and proxies /api to the Flask API.
- Flask connects to PostgreSQL and Redis on the private Compose network.
- Redis stores shared rate-limit counters and is not published directly to the internet.
- PostgreSQL and the Flask API are not published directly to the internet.
- The OpenAI key is optional and remains in the backend environment only.

## Prerequisites

- A Linux VM/VPS with Docker Engine and the Docker Compose plugin.
- A domain whose DNS A/AAAA records point to the VM.
- Firewall rules allowing inbound TCP 80 and 443 only (plus SSH restricted to your IP).
- A strong, unique PostgreSQL password and two distinct random application secrets.

## Prepare the host

1. Install Docker Engine and Compose using the official instructions for your Linux distribution.
2. Clone the repository and check out the reviewed commit you intend to deploy.
3. Create a root .env file; do not commit it:

```dotenv
APP_ENV=production
DOMAIN=demo.example.com
POSTGRES_PASSWORD=replace-with-a-long-random-password
SECRET_KEY=replace-with-a-random-secret-at-least-32-characters
JWT_SECRET_KEY=replace-with-a-different-random-secret-at-least-32-characters
CORS_ORIGINS=https://demo.example.com
RATELIMIT_STORAGE_URI=redis://redis:6379/0
TRUSTED_PROXY_HOPS=2
JWT_COOKIE_SAMESITE=Lax
CLAIMFLOW_EMBEDDINGS_ENABLED=false
CLAIMFLOW_RERANKER_ENABLED=false
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.6
```

Generate secrets on the host with a cryptographically secure generator, for example openssl rand -hex 32. Generate three separate values; use the first for POSTGRES_PASSWORD and separate values for the two application secrets. Use different values for POSTGRES_PASSWORD, SECRET_KEY and JWT_SECRET_KEY. Never paste secrets into GitHub issues, screenshots, recordings or chat.

## Start with HTTPS

Run from the repository root:

```bash
docker compose --profile production up -d --build
docker compose ps
docker compose logs --tail=100 caddy api web db seed
```

Caddy obtains and renews TLS certificates automatically after DNS and firewall are correct. If certificate issuance fails, inspect Caddy logs and DNS before exposing any service another way.

## Verify

- Visit https://demo.example.com/api/health and expect status ok.
- Visit https://demo.example.com/api/ready and expect database reachable.
- Confirm responses include X-Request-ID and the limiter uses the Redis service.
- Confirm the login response sets a Secure HttpOnly session cookie and does not return the JWT in JSON.
- Visit https://demo.example.com and confirm the frontend loads.
- Sign in with the demo credentials only if this deployment is intentionally a fictional demo.
- Check customer and admin workflows, PDF size/page limits, policy lookup, settlement audit, saved snapshot and admin settlement gate.
- Confirm ports 5000 and 5432 are not publicly reachable.
- Confirm browser requests use HTTPS and the frontend calls same-origin /api.
- Confirm unsafe cookie-authenticated requests include the double-submit CSRF header and logout clears session cookies.
- For this Caddy → Nginx → Flask chain, set TRUSTED_PROXY_HOPS=2; set the value to the actual trusted proxy chain if topology changes.

## Demo-account warning

The seeded demo accounts and passwords are intentionally public in this repository. A public deployment with those credentials is a shared fictional demo, not a secure private staging environment. Anyone who knows the credentials can sign in and create or modify demo data. Do not enter real personal, policy or financial information. For a private evaluation, restrict access at the network / reverse-proxy layer or implement proper account provisioning and access controls before sharing the URL.

Do not expose this deployment as a real insurance service. Shared rate limiting and migrations are implemented, but this demo still lacks malware scanning, refresh-token rotation/revocation, account recovery, formal privacy operations, immutable audit retention and tested disaster recovery.

## Operations

- Back up PostgreSQL before upgrades and test restores. The migration scripts live in `backend/migrations`; Compose runs `flask --app run db upgrade` before the one-shot seeder. Locally, run this from the **backend** folder before `python -m app.seed`.
- Set TRUSTED_PROXY_HOPS to the exact trusted proxy chain. Do not trust arbitrary forwarded headers from untrusted clients.
- Optional FastEmbed models are disabled by default. First use may download model artefacts; pre-warm the cache and measure resource usage before enabling them on a public demo host.
- Review logs for errors without logging tokens, source documents or personal data.
- Rotate application secrets if exposed; rotating JWT_SECRET_KEY invalidates existing access tokens.
- Update images and dependencies deliberately, run CI, and deploy a reviewed commit.
- Roll back to the previous image/commit if health checks or critical user flows fail.
- Set a retention and shutdown date for the demo database; delete it when the demo is over.

## Limitations

- This runbook does not create cloud resources or deploy the app for you; you need your own host, domain and DNS access.
- No screenshots or user-validation outcomes are generated by deployment.
- SQLite is for local development. Use PostgreSQL for this multi-container deployment.
