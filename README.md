> Baseline update: follow the locked installation below and [migration/CI runbook](docs/baseline.md). Dependency scan results and disposition are in [the advisory register](docs/dependency-advisories.md).

> Security update: milestone 1 adds configured Clerk v2 verification, MFA for admins, one-time onboarding and default-off money operations. Follow [the security setup](docs/milestone-1-security.md). **Real-money launch remains blocked** by the [unapproved partner operating model](docs/payment-operating-model.md) and remaining audit findings.

<div align="center">

# 💳 PaySure

### Milestone-Based Payment Protection Sandbox

*A prototype for milestone-based freelance payment protection.*

[Demo URL](https://paysure-ashen.vercel.app) · [Engineering report](docs/TRANSACTIONAL_SCALABILITY.md) · [Release checklist](docs/release-checklist.md)

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.142-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)](https://postgresql.org)

</div>

---

## 📋 Table of Contents

- [Sandbox results](#sandbox-results)
- [Overview](#-overview)
- [Features](#-features)
- [How It Works](#-how-it-works)
- [Tech Stack](#-tech-stack)
- [System Architecture](#-system-architecture)
- [Database Design](#-database-design)
- [API Reference](#-api-reference)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
- [Environment Variables](#-environment-variables)
- [Running Tests](#-running-tests)
- [User Roles](#-user-roles)
- [Authors](#-authors)

---

## Sandbox results

[Verified CI run at b141049](https://github.com/Krishna0659/PaySure/actions/runs/50021668133) · **356 backend tests passed**, up from 333 on the original revision. All eight jobs passed, including the browser journey, migration checks, both dependency audits and the HTTP load tests.

| Four virtual users on an isolated API | Completed workflows/s | HTTP p50 | HTTP p95 | HTTP p99 |
|---|---:|---:|---:|---:|
| Create an invoice with two milestones | 75.13 | 51.75 ms | 64.54 ms | 74.64 ms |
| Submit, approve and release a funded milestone | 24.70 | 43.42 ms | 82.42 ms | 100.69 ms |

The two successful scenarios completed 200 invoices and 40 releases. Separate runs checked 200 invalid totals and 40 duplicate callback and approval races. All four runs recorded zero unexpected responses and passed the accounting checks. Latency percentiles describe HTTP requests, including setup and verification. These short, synthetic workloads use local payment adapters. Production capacity and official provider integration remain unverified.

- **Accounting and recovery.** Integer-paise journal entries, scoped provider references and attempt fencing protect concurrent operations. Tests cover disputed allocations, late events, throttling and a process crash after simulated provider acceptance. Internal settlement never proves bank credit.
- **Worker scaling.** One, two and four Linux worker processes each completed 200 jobs with zero deadlocks. The default remains one lane because scaling varied across trials. A PostgreSQL advisory lock and a five-minute database gate coordinate reconciliation.
- **Query performance.** On 51,000 inbox rows the active-claim index reduced median query time from 7.325 ms to 0.025 ms in this run. The test used seven measured selections after warm-up on each revision.
- **Operations.** Request IDs, timing logs, pool gauges and queue-age alerts support investigation. The encrypted restore drill compared 34 tables in 0.197 seconds including target creation, with zero accounting drift. It rejected tampering and excluded a post-backup marker. Persistent scheduling, offsite recovery and paging still need deployment verification.

### Run and verify the upgrade

In an isolated sandbox, back up the database and run `uv run --frozen alembic upgrade head` from `backend/` with the migration owner. Revision `d6e7f8a9b0c1` builds an index that can block writes during creation. Plan a maintenance window for populated databases. Start the API and workers with restricted credentials and verify `/ready`. Keep all money and provider approval switches off.

Run `python -m app.commands.worker` from the activated backend environment. Set `WORKER_CONCURRENCY` to 1–8 and select queues using `WORKER_ROLES` (default `inbox,jobs,email,settlement,reconcile`). Use a direct or session-pooled PostgreSQL connection for advisory locking.

[Transaction boundaries](docs/CONCURRENCY_MODEL.md) · [Financial rules](docs/FINANCIAL_INVARIANTS.md) · [Reproduce benchmarks](docs/PERFORMANCE_REPORT.md) · [Worker operations](docs/WORKER_SCALING.md) · [Restore procedure](docs/RECOVERY_DRILL.md) · [Tradeoffs and review gaps](docs/ENGINEERING_TRADEOFFS.md)

## 🌟 Overview

**PaySure** is a full-stack sandbox for milestone-based freelance payments. It models a common problem for clients and freelancers.

> *Clients fear paying for work that isn't delivered. Freelancers fear delivering work without payment.*

The prototype models funding, milestone acceptance, disputes, refunds and releases using simulated provider responses. PaySure is not an approved escrow custodian. **Real-money operation remains blocked.**

**Domain:** FinTech / Freelance / Gig Economy  
**Target Market:** India (INR currency, Razorpay payment gateway)  
**Version:** 1.0.0

---

## ✨ Features

Implemented surfaces below are not a guarantee of financial correctness. Money operations are disabled by default; see the audit blockers in the baseline runbook.

| Feature | Description |
|---------|-------------|
| 🔐 **Secure Authentication** | Clerk-powered OAuth/SSO with JWT verification (RS256) |
| 🧾 **Invoice Management** | Create, send, cancel, and track invoices with milestone breakdowns |
| 🏁 **Milestone Lifecycle** | Full state machine: `pending → in_progress → submitted → approved → released` |
| 🔒 **Escrow Engine** | Client funds locked per invoice; released milestone-by-milestone |
| 💰 **Wallet System** | Journal-derived earned entitlement, project allocations and provider reservations; reusable balances disabled |
| 💳 **Razorpay Integration** | Payment orders, HMAC-SHA256 signature verification, webhook support |
| ⚖️ **Dispute Resolution** | Client raises dispute → Admin reviews → Admin resolves (pay/refund) |
| 📝 **Application System** | Freelancers apply to funded projects with proposals; clients accept/reject |
| 💬 **Real-Time Chat** | Per-invoice WebSocket chat rooms with message persistence |
| ⏱️ **Auto-Approval** | Optional bilateral policy: durable release after 24h from explicit recipient acknowledgement; disputes hold automation |
| 📧 **Email Notifications** | Pluggable provider (SendGrid / Resend) for key lifecycle events |
| 🛡️ **Admin Dashboard** | Platform-wide oversight: users, invoices, transactions, activity logs |
| 📊 **Role-Aware Dashboard** | Distinct stats views for freelancers vs clients |
| ⭐ **Ratings System** | Client-to-freelancer reviews after completion; reciprocal reviews are not implemented |

---

## ⚙️ How It Works

```
Step 1: Freelancer creates an invoice with milestone breakdown
         └─→ Sends it to the client

Step 2: Client funds the invoice through verified Razorpay checkout
         └─→ Funds are locked in escrow (safe — neither party can touch)

Step 3: Freelancers apply to the funded project
         └─→ Client selects and accepts one freelancer

Step 4: Work begins milestone by milestone
         Freelancer works → Submits → Client Reviews:
           ✅ Approve work → Explicit release creates earned entitlement; provider transfer is separate
           ❌ Reject   → Freelancer reworks and resubmits
           ⚠️ Dispute  → Admin intervenes and decides
         (Auto-approved after 24h if client doesn't respond)

Step 5: All milestones completed → Escrow fully released → Invoice marked complete
```

---

## 🛠 Tech Stack

### Backend
| Technology | Role |
|-----------|------|
| **Python 3.13** | Runtime |
| **FastAPI** | REST API framework (async ASGI) |
| **SQLAlchemy 2.x** | ORM (modern `Mapped` style) |
| **PostgreSQL** | Primary database |
| **Alembic** | Database migrations (9 revisions) |
| **Clerk** | Authentication (JWT/JWKS, RS256) |
| **Razorpay** | Payment gateway |
| **PyJWT + cryptography** | Configured RS256 verification |
| **bcrypt 5** | Legacy bcrypt verification and bounded new password hashing |
| **pydantic-settings** | Environment config |
| **Uvicorn** | ASGI server |
| **SendGrid / Resend** | Email (pluggable adapters) |

### Frontend
| Technology | Role |
|-----------|------|
| **React 19** | UI framework |
| **Vite 8** | Build tool / dev server |
| **React Router DOM v7** | Client-side routing |
| **Tailwind CSS v4** | Utility-first styling |
| **Local React components** | Application UI components |
| **Framer Motion v12** | Animations and transitions |
| **Clerk React** | Auth UI + session management |
| **Browser fetch** | HTTP client |
| **Three.js** | 3D visual effects |
| **Lucide React** | Icon library |
| **Geist + Cabinet Grotesk** | Typography |

### Testing & Dev Tools
| Tool | Purpose |
|------|---------|
| pytest + httpx | Backend integration tests |
| pytest-asyncio | Async test support |
| black | Code formatter |
| uv / pip-audit | Locked Python installation and advisory checks |
| Node test runner | Frontend configuration contracts |
| ESLint | Frontend linting |

---

## 🏗 System Architecture

```
┌─────────────────────────────────────────┐
│           React SPA (Vite)              │
│   Clerk Auth · fetch · Framer Motion   │
└────────────────┬────────────────────────┘
                 │ REST (JWT Bearer) + WebSocket
                 ▼
┌─────────────────────────────────────────┐
│         FastAPI Backend (Python)        │
│                                         │
│  ┌─────────────────────────────────┐   │
│  │  CORS · Auth · Exception Handler │   │
│  └──────────────┬──────────────────┘   │
│                 │                       │
│  ┌──────────────▼──────────────────┐   │
│  │        API Router /api/v1        │   │
│  │  users · invoices · milestones   │   │
│  │  escrow · payments · disputes    │   │
│  │  wallet · applications · admin   │   │
│  │  chat (WebSocket) · webhook      │   │
│  └──────────────┬──────────────────┘   │
│                 │                       │
│  ┌──────────────▼──────────────────┐   │
│  │     Service Layer (Business)     │   │
│  └──────────────┬──────────────────┘   │
│                 │                       │
│  ┌──────────────▼──────────────────┐   │
│  │   SQLAlchemy ORM + PostgreSQL    │   │
│  └─────────────────────────────────┘   │
└────────┬─────────────┬──────────────────┘
         │             │
    ┌────▼────┐   ┌────▼──────┐   ┌─────────┐
    │  Clerk  │   │ Razorpay  │   │ Email   │
    │  Auth   │   │ Payments  │   │ Service │
    └─────────┘   └───────────┘   └─────────┘
```

---

## 🗄 Database Design

### Core entities (simplified schema)

```
users ──────────────────────────────────────────┐
  │  (freelancer_id)                             │
  │  (client_id)                                 │
  ├─────────────< invoices >──────────────────── │
  │                   │                          │
  │              (1:1)│                          │
  │               escrow ──────< payments        │
  │                   │                          │
  │           (cascade)│                         │
  │              milestones ──────1 dispute       │
  │                                              │
  │           (cascade)│                         │
  │              applications                    │
  │                                              │
  └──────────────────1 wallet                    │
                          │                      │
                     wallet_transactions ─────── ┘
```

`messages`, `ratings` and `security_events` supplement the core tables pictured above.

### Key Enumerations

| Model | States |
|-------|--------|
| **Invoice** | `draft` → `sent` → `funded` → `in_progress` → `completed` / `cancelled` / `disputed` |
| **Milestone** | `pending` → `in_progress` → `submitted` → `approved` → `released` / `refunded` / `disputed` |
| **Escrow** | `created` → `funded` → `partially_released` → `fully_released` / `refunded` / `disputed` |
| **Dispute** | `open` → `under_review` → `resolved_release` / `resolved_refund` → `resolved` / `closed` |
| **Payment** | `pending` → `captured` / `failed` / `refunded` |
| **User Role** | `freelancer` / `client` / `admin` |

---

## 📡 API Reference

**Base URL:** `http://localhost:8000/api/v1`  
**Auth:** `Authorization: Bearer <clerk_jwt>` on all protected routes  
**Docs:** Swagger UI → `/docs` · ReDoc → `/redoc`

### Core Endpoints

<details>
<summary><strong>👤 Users</strong></summary>

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/users/me` | Any | Get current user profile |
| PUT | `/users/me` | Any | Update full name and phone only |
| POST | `/users/me/onboarding` | Any | Choose client/freelancer once; server completes onboarding |
| GET | `/users/me/dashboard` | Any | Role-aware dashboard stats |
| GET | `/users/{id}` | Admin | Fetch any user by ID |
| GET | `/users/` | Admin | List all users (paginated) |

</details>

<details>
<summary><strong>🧾 Invoices</strong></summary>

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/invoices/` | Any | Create invoice (DRAFT status) |
| GET | `/invoices/` | Any | List invoices for current user |
| GET | `/invoices/{id}` | Any | Get invoice detail + milestones + escrow |
| PUT | `/invoices/{id}` | Freelancer | Update invoice (draft/sent only) |
| POST | `/invoices/{id}/send` | Freelancer | Send to client (DRAFT → SENT) |
| POST | `/invoices/{id}/fund` | Client | Disabled unless reusable balances have explicit partner approval |
| POST | `/invoices/{id}/cancel` | Any | Cancel invoice (pre-funding) |
| POST | `/invoices/{id}/terminate` | Client | Terminate project; refund remaining escrow |

</details>

<details>
<summary><strong>🏁 Milestones</strong></summary>

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/milestones/` | Any | Create milestone |
| GET | `/milestones/invoice/{id}` | Any | List milestones for invoice |
| PUT | `/milestones/{id}` | Any | Update milestone (pending/in_progress) |
| POST | `/milestones/{id}/submit` | Freelancer | Submit work (IN_PROGRESS → SUBMITTED) |
| POST | `/milestones/{id}/approve` | Client | Approve work (SUBMITTED → APPROVED) |
| POST | `/milestones/{id}/reject` | Client | Send back for rework |
| POST | `/milestones/{id}/dispute` | Client | Raise dispute |
| POST | `/milestones/{id}/release` | Client | Approve + release payment in one step |

</details>

<details>
<summary><strong>💰 Wallet & Payments</strong></summary>

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/wallet` | Any | Get wallet balance + escrow balance |
| — | `/wallet/deposit` | — | Removed; synthetic deposits are not supported |
| GET | `/wallet/transactions` | Any | Transaction history |
| POST | `/payments/create-order` | Client | Create Razorpay order |
| POST | `/payments/verify` | Any | Verify payment signature; fund escrow |
| GET | `/payments/summary` | Any | Role-aware payment summary |
| GET | `/payments/escrow/{id}` | Any | Payment audit trail for escrow |

</details>

<details>
<summary><strong>⚖️ Disputes</strong></summary>

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/disputes/` | Any | Raise dispute on milestone |
| GET | `/disputes/my` | Any | List own disputes |
| GET | `/disputes/` | Admin | All platform disputes |
| POST | `/disputes/{id}/review` | Admin | Mark as under review |
| POST | `/disputes/{id}/resolve` | Admin | Resolve (release or refund) |

</details>

<details>
<summary><strong>📝 Applications</strong></summary>

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/applications/` | Freelancer | Apply to funded project |
| GET | `/applications/mine` | Freelancer | View own applications |
| GET | `/applications/invoice/{id}` | Client | View applicants for invoice |
| POST | `/applications/{id}/approve` | Client | Accept application → assign freelancer |
| POST | `/applications/{id}/reject` | Client | Reject application |

</details>

<details>
<summary><strong>🛡️ Admin</strong></summary>

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/admin/stats` | Admin | Platform-wide statistics |
| GET | `/admin/invoices` | Admin | All invoices |
| GET | `/admin/users` | Admin | All registered users |
| GET | `/admin/transactions` | Admin | All payment transactions |
| GET | `/admin/logs` | Admin | Recent activity log |

</details>

<details>
<summary><strong>💬 WebSocket Chat</strong></summary>

```
ws://localhost:8000/api/v1/ws/chat/{invoice_id}?token=<clerk_jwt>
```
- Bidirectional real-time chat per invoice
- Only accessible by the invoice's client and freelancer
- Messages persisted to database
- Offline recipients notified by email

</details>

<details>
<summary><strong>🔔 Razorpay Webhook</strong></summary>

```
POST /payments/webhook
Header: X-Razorpay-Signature: <hmac_sha256>
```
Handles: `payment.captured`, `payment.failed`, `refund.processed`

</details>

---

## 📁 Project Structure

```
PaySure/
├── backend/
│   ├── app/
│   │   ├── main.py              # App factory + CORS + routers
│   │   ├── api/v1/              # Route handlers (14 modules)
│   │   ├── core/
│   │   │   ├── config.py        # Pydantic settings (env vars)
│   │   │   ├── security.py      # Clerk JWT + RBAC
│   │   │   └── logging.py
│   │   ├── db/                  # SQLAlchemy base + session
│   │   ├── models/              # ORM models
│   │   ├── schemas/             # Pydantic request/response DTOs
│   │   ├── services/            # Business logic (15 service files)
│   │   └── utils/               # Exception handlers + response helpers
│   ├── alembic/                 # 9 migration revisions
│   ├── tests/                   # PostgreSQL, security and business tests
│   ├── pyproject.toml           # Build + tooling config
│   └── requirements.txt
└── frontend/
    └── src/
        ├── App.jsx              # Routes + auth guards
        ├── pages/               # 11 page components
        ├── components/          # Local shared UI components
        ├── context/             # UserContext (global user state)
        ├── lib/                 # Auth guard HOCs
        ├── hooks/               # Custom React hooks
        └── lib/config.js        # Validated API / WebSocket origins
```

---

## 🚀 Getting Started

Supported baseline: **Python 3.13.11, uv 0.12.23, PostgreSQL 18.4, Node 24.19.0, npm 12.2.0**. Runtime pins live in `backend/.python-version` and `frontend/.node-version`. Other major runtime/database versions are unverified. Docker Compose is optional; an existing local PostgreSQL installation also works.

From the repository root, provision the local development and empty test databases:

```bash
docker compose up -d --wait postgres
python -m pip install uv==0.12.23
```

Compose binds PostgreSQL to loopback and uses example credentials only. If using your own PostgreSQL, create databases `paysure` and `paysure_test`; the local test role needs CREATEDB for isolated migration fixtures. Never point tests at a production database. Do not delete an existing volume to repair a migration failure.

### Backend Setup

```bash
cd backend
uv sync --frozen --all-extras --group dev
cp .env.example .env
# Edit Clerk trust settings for your own TEST Clerk instance before signing in.
uv run --frozen alembic upgrade head
uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`/health` confirms the process responds; it is not a database readiness probe. `/docs` and `/redoc` are available only with `OPENAPI_ENABLED=true` (the example defaults to false). Database readiness/schema compatibility is covered by migration tests.

`uv.lock` is authoritative. For runtime-only installation use `uv sync --frozen --no-dev`; add `--extra payments`, `--extra sendgrid` only for the chosen provider. All providers are installed in CI to catch optional integration import/dependency problems. Installing a provider does not enable money operations.

A pip alternative is `python -m pip install --require-hashes -r requirements-dev.txt` in a Python 3.13 virtual environment, run from `backend`. `requirements.txt` contains core runtime dependencies; `requirements-providers.txt` adds all provider extras; `requirements-dev.txt` includes all providers, tests and build/audit tools. These files are generated from the same lock, not independently maintained. See [baseline](docs/baseline.md) for exporting and packaging.

### Frontend Setup

In a second shell from the repository root:

```bash
cd frontend
npm install --global npm@12.2.0
npm ci
cp .env.example .env.local
# Set VITE_CLERK_PUBLISHABLE_KEY to your TEST instance's publishable key.
npm run dev
```

The frontend runs at `http://localhost:5173`. Use **`VITE_API_URL=http://localhost:8000`**, with no `/api/v1` suffix. `VITE_WS_URL=ws://localhost:8000` is optional; it otherwise derives from the API origin. The old `VITE_API_BASE_URL` name is rejected. Missing or invalid URL/key configuration fails at build and browser startup instead of sending requests to `undefined`.

## 🔧 Environment Variables

The canonical templates are [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example). Keep secrets out of `VITE_*`; everything with that prefix is public in the browser bundle.

- Backend `DATABASE_URL` defaults in the example to the local Compose database. `SECRET_KEY` remains required by legacy application configuration but does not sign Clerk tokens.
- Clerk requires `CLERK_ISSUER`, fixed `CLERK_JWKS_URL`, `CLERK_AUTHORIZED_PARTIES` and, when applicable, `CLERK_AUDIENCE`. Match the frontend origin and Clerk tenant. See [authentication contract](docs/milestone-1-security.md).
- `ALLOWED_ORIGINS` and `FRONTEND_URL` must match the frontend origin. `OPENAPI_ENABLED=false` hides schema/docs; debug remains off.
- `EMAIL_PROVIDER` is empty by default. Set the chosen provider and its API key only after installing its extra.
- Leave `LIVE_MONEY_ENABLED=false`, `PAYMENT_OPERATING_MODEL_APPROVED=false`, approval reference and Razorpay keys empty. There is no mock fallback or public deposit endpoint. [Partner decisions remain unapproved](docs/payment-operating-model.md).

## 🧪 Running Tests

Tests require an **empty local PostgreSQL test database**. They apply Alembic migrations, then isolate each business test in an outer transaction. They never create financial schemas with `create_all` or silently install compatibility packages.

```bash
cd backend
export TEST_DATABASE_URL=postgresql://paysure:paysure@127.0.0.1:5432/paysure_test
uv run --frozen --all-extras --group dev pytest -q -m migration
uv run --frozen --all-extras --group dev pytest -q -m 'not migration and not application_defect'
uv run --frozen --all-extras --group dev pytest -q -rx -m application_defect
```

The final command runs the repaired conservation contracts separately. Their expected-failure allowances were removed; every assertion is now required to pass. Infrastructure and application failures remain separate CI jobs. Existing legacy business tests, signed-token security tests, bcrypt compatibility vectors and migrated-schema dashboard queries run with the same declared dependencies.

```bash
cd frontend # from repository root
npm test
npm run lint
npm run build
npm audit --audit-level=low
```

Run `uv run --frozen --all-extras --group dev pip-audit --local` from `backend`. CI checks migration/data preservation, backend tests, packaging, frontend build/lint/configuration and all dependency groups. See [baseline and known defects](docs/baseline.md).

---

## 👥 User Roles

| Role | Capabilities |
|------|-------------|
| **Freelancer** | Create invoices · Define milestones · Apply to funded projects · Submit work · Earn entitlement; request partner-backed settlement |
| **Client** | Fund invoices through verified checkout · Accept/reject freelancer applications · Approve/reject/dispute milestones · Propose mutually accepted exits |
| **Admin** | Full platform visibility · Resolve disputes · View all users, invoices, transactions · Access activity logs |

> **Role Assignment:** On first login via Clerk, users are prompted to choose their role during onboarding. **Roles are permanently locked after onboarding** and cannot be changed.

---

## 🔮 Future Roadmap

- [ ] Verify sustained worker capacity and offsite recovery in an isolated deployment
- [ ] PDF invoice export
- [ ] File attachments in chat (S3 / Cloudflare R2)
- [ ] Freelancer discovery marketplace
- [ ] Stripe integration for international payments
- [ ] Mobile application (React Native)
- [ ] KYC/KYB verification (Aadhaar/PAN) for Indian compliance
- [ ] Advanced analytics dashboard with revenue charts

---

## 👨‍💻 Authors

| Name | Email | Institution |
|------|-------|-------------|
| **Krishna Gaur** | s24cseu0659@bennett.edu.in | Bennett University |

---



---

<div align="center">

**PaySure** — *Secure payments, every milestone.*

Built with ❤️ at Bennett University

</div>

## Implementation and release status

The security and financial hardening work is recorded in `docs/milestone-1-security.md`, `docs/baseline.md`, and the milestone 3–10 documents. `docs/release-evidence-mapping.md` maps all original 35 findings and 78 checks. `docs/release-checklist.md` is the release authority: **local passing tests do not approve live money**.

Run the durable worker separately with `python -m app.commands.worker`. GET requests never settle milestones. Optional automatic approval requires both parties' versioned policy acceptance and a client in-app acknowledgement before its 24-hour clock starts. Missing email configuration holds visible outbox work; it does not print messages as a successful delivery. SendGrid signed event intake is `/webhooks/sendgrid`; configure its fixed verification key.

Financial commands use the paise journal. Existing unexplained wallet/escrow values are quarantined. Internal earned/refund entitlements do not confirm bank credit. Provider transfers require the approved Route model, a verified beneficiary, MFA and holds. Reusable wallet funding stays off unless separately approved.

Production reference deployment and recovery instructions are in `docs/milestone-10-operations.md` and `infra/deploy/`. `OPENAPI_ENABLED` controls docs/schema visibility separately from debug. `/ready` checks DB schema and the runtime role; it does not certify partner/legal readiness. Production also requires the persisted incident money gate, whose missing state is disabled.

The complete backend suite requires PostgreSQL 18 client tools (`pg_dump` and `pg_restore`) for its mandatory encrypted restore test. Set `PG_BIN` to their directory when outside PATH. Run `PG_BIN=/usr/lib/postgresql/18/bin uv run --project backend --frozen --all-extras --group dev pytest backend`. Tests use only a local `paysure_test*` database and create isolated temporary databases. Use `frontend/tests/browser/vite.config.js` and `backend/tests/browser_server.py` only for the isolated browser journey documented in CI; they are not authentication fallbacks in production.
