# Milestone 1 security controls

## Authentication contract

Only Clerk v2 browser session JWTs are supported. Configure `CLERK_ISSUER`, its exact `CLERK_JWKS_URL` (`issuer + /.well-known/jwks.json`), and comma-separated `CLERK_AUTHORIZED_PARTIES`. The issuer must be HTTPS with no path/trailing slash. Missing trust configuration disables authenticated access with 503. No token value can choose the fetch host, URL or algorithm; JWKS redirects are forbidden.

RS256 signature, nonempty subject, exact issuer, integer expiration/issued-at/not-before, v2 version, nonempty session ID and allowed `azp` are required. Expired/future/unsigned tokens fail with 401. Configure `CLERK_AUDIENCE` when the session includes an audience; then that audience is required. With no configured audience, tokens carrying an audience are rejected. Origin-less clients, v1 tokens and custom JWT templates are deliberately unsupported; do not relax this contract to work around a misconfigured frontend.

The single trust-domain JWKS cache has a 300-second default TTL (allowed 30–600), at most 32 fetched keys, 64 KiB response limit and a 5-second network timeout. Unknown keys trigger controlled refresh at most once per 30 seconds (allowed 5–60). On expiry, failed refresh returns 503 and never extends stale trust. Rotation to a new key can fail briefly during cooldown. Each process has its own bounded cache.

Email matching never links Clerk identities. Existing users are resolved only by Clerk subject, with account-active enforcement before any writes. Email conflicts return 409, or 403 for disabled records. Account linking/recovery needs a separate verified process; no automatic linking endpoint is provided. WebSockets use the same verifier and account checks on connection and before every message write or broadcast delivery. Expired sessions reconnect with a fresh Clerk token; disabled/unauthorized accounts stop reconnecting. Idle connections are checked before the next send or delivery; session revocation at Clerk is bounded by token expiry, not actively polled.

Privileged accounts require signed `fva` claims showing both factors verified within 10 minutes (configurable 1–15), and cannot use impersonation sessions. This check covers all admin HTTP identity paths, including admin overrides in ordinary resource routes, plus WebSockets. Configure Clerk MFA/reverification on the operator account before bootstrap. The frontend does not yet contain a dedicated step-up flow; refresh verification through Clerk when access returns 403.

References: [Clerk session tokens](https://clerk.com/docs/guides/sessions/session-tokens) and [manual verification](https://clerk.com/docs/guides/sessions/manual-jwt-verification).

## Profile and onboarding API

`PUT /api/v1/users/me` accepts only full name and phone. Extra/protected fields return 422; explicit null name is rejected. `POST /api/v1/users/me/onboarding` accepts full name, optional phone and client/freelancer role. Completion is set by a conditional server update exactly once. Repeated onboarding returns 409. Admin role, onboarding flags, identity/email and active status cannot be self-assigned. Admin profile updates cannot change roles or onboarding flags either. Forbidden writes are rejected, never replaced with NULL.

## First admin bootstrap

Apply migrations first with `alembic upgrade head`. Have the intended Clerk user authenticate and complete onboarding normally. An authorized operator with database access reviews the exact Clerk subject and change ticket, temporarily enables `ADMIN_BOOTSTRAP_ENABLED=true` in a controlled shell, and runs from `backend`:

```bash
python -m app.commands.bootstrap_admin --clerk-id user_EXACT_SUBJECT --confirm-clerk-id user_EXACT_SUBJECT --approval-reference 'Approved change ticket CHANGE-123'
```

Disable the bootstrap setting immediately afterward. The target must be active and onboarded. The command rejects an existing admin and records the role change and durable `security_events` row in one database commit. A unique bootstrap event prevents concurrent/repeated bootstrap, including after account removal. The OS operator, subject target and approval reference are retained independently of user deletion. Events appear in the MFA-protected admin logs. There is no API for elevation or event editing. Additional admin provisioning/recovery requires a separately reviewed mechanism; direct database maintenance can bypass application protections and must be access controlled.

## Payments and test infrastructure

There is no public deposit route or synthetic deposit service. Missing Razorpay configuration/SDK returns 503; no mock order is generated. Legacy mock orders cannot be captured. Checkout callbacks verify constant-time HMAC against the stored order, enforce owner/order binding and check the provider's captured payment ID, amount, currency and capture status. See [payment operating model](payment-operating-model.md) for default-off money controls and launch blockers.

Follow [the PostgreSQL baseline](baseline.md) to install from `uv.lock` and run tests. Milestone 2 replaces SQLite/create_all with a migrated PostgreSQL schema and per-test outer transactions; the legacy dependency compatibility workaround is no longer used. Business-test identities use a test-owned FastAPI dependency override. Authentication tests do not override the verifier: RSA-signed tokens go through the real verifier, with only JWKS transport replaced. Provider doubles exist only in `backend/conftest.py` and explicitly opt test cases into money operations with a test-only approval reference. No live provider request or real payment credential is required.

Audit acceptance mapping in `tests/test_milestone1_security.py`: T02 unsigned tokens; T03–T05 role/onboarding/null protection; T06 removed deposits; T40 absent provider/mock/fake capture; T48 disabled WebSockets; T55 issuer attacks; T56 required claims; T59 missing auth/privilege checks; T63 time/algorithm/signature failures. Cache rotation/outages, audience/party checks, email collisions, MFA, bootstrap and money gates have additional regression coverage.

## Historical milestone 1 validation on 7 October 2026

These results predate milestone 2; see [the current baseline](baseline.md) for PostgreSQL and full lint/build verification.

- Full backend suite: `python -m pytest -q` — **156 passed**, including 86 milestone 1 acceptance/security checks and 70 existing checks. Authentication-facing existing tests now use real signed-token verification too.
- Frontend: `vite build` — **passed**. ESLint on the changed onboarding page, wallet page and WebSocket hook — **passed**. Build warnings remain for existing font paths, Browserslist data and bundle size; this is not a whole-repository lint clean-up.
- PostgreSQL: all eight migrations applied to a new local test database through `c3d4e5f6a7b8`; the actual bootstrap command persisted the admin role and matching security event. The isolated server was stopped after verification.
- `git diff --check` — **passed**.
- Real Clerk tenant settings, browser MFA/reverification and Razorpay network capture/settlement are **UNVERIFIED**. Tests replace only provider/JWKS transport and use synthetic users, local keys and isolated databases. Money stays off. Successful migration execution does not resolve the older schema defects listed in the audit.
