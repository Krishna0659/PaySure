# Milestone 2: reproducible installation, schema and CI

Scope: F13, F21, the configuration half of F33, and F35. Milestone 1's authentication, role and money gates remain in place. This work does not resolve the audit's remaining financial invariants, transaction atomicity, disputes or reconciliation defects. Real money remains disabled.

## Supported installation

Use Python 3.13.11, uv 0.12.23, PostgreSQL 18.4, Node 24.19.0 and npm 12.2.0. Follow the root README and environment examples. CI pins these versions. Other Python/Node/PostgreSQL major versions are not certified by this baseline.

`backend/pyproject.toml` declares core runtime dependencies, optional `payments`/`sendgrid` provider extras, a `test` group and a `dev` group that includes test/build/audit tooling. `uv.lock` records exact versions and hashes from public PyPI. Frontend dependencies are locked by `package-lock.json` and installed with `npm ci`.

Core installation does not install provider SDKs. The installed core wheel was smoke-tested without them. Missing Razorpay dependencies/configuration fail closed; provider doubles remain exclusively in tests. CI installs all provider extras, so optional dependencies are audited too.

To update Python dependencies, edit the relevant constraint, run `uv lock --project backend`, review the diff, then run `bash scripts/export-requirements.sh` with uv on PATH. The three generated requirements files include hashes and no local/editable path. `uv lock --check` and regeneration/diff run in CI. Do not hand-edit the exports. For npm, make deliberate compatible manifest updates and regenerate the lock; do not use `audit fix --force`.

Packaging uses `setuptools.build_meta` and the actual `backend/README.md`. Build dependencies also belong to the locked dev group. From `backend`, run:

```bash
uv sync --frozen --all-extras --group dev
uv run --frozen --all-extras --group dev python -m build --no-isolation
```

Both wheel and source archive are checked. The wheel contains application code; deploy migrations and `alembic.ini` from the repository release alongside it. Do not run migration deployment from the wheel alone. The absent MIT license claim was removed; no new license grant has been invented.

## Forward migration and existing data

Head is `d4e5f6a7b8c9`, after milestone 1's `c3d4e5f6a7b8`. All eight earlier migration files are unchanged. The ninth revision:

- Adds nullable `milestones.submission_notes` as TEXT. Existing milestones receive NULL; already patched TEXT values are preserved. Incompatible existing column definitions abort the upgrade.
- Adds the `resolved` dispute enum label without renaming/removing prior resolution states or changing stored dispute rows.
- Brings application pair uniqueness into ORM metadata and ensures it exists in migrated/drifted databases.
- Aligns ORM defaults with existing migrated defaults for application status, wallet balances/currency and wallet-transaction currency/status. The migration repairs missing defaults without rewriting existing values.

Before adding uniqueness it locks application writes, checks duplicate `(invoice_id, freelancer_id)` pairs and **aborts with conflicting keys** if any exist. It never arbitrarily picks a winner, deletes applications, nulls foreign keys, revalues balances or discards payment/ledger rows. Duplicate handling is an explicit operator reconciliation decision, not automatic cleanup. The tests prove rollback keeps records and the old Alembic revision intact.

Upgrade procedure for a populated deployment:

1. Keep money off. Back up the PostgreSQL database and verify a restorable copy. Run this upgrade against that copy first.
2. Pause application writers for deployment. Inspect duplicate application keys; if the migration reports them, retain all source records and investigate accepted proposals/assignments. Record an approved reconciliation plan before altering any historical application. This milestone intentionally does not guess that business decision.
3. Install the locked release, set the intended `DATABASE_URL`, then run `uv run --frozen alembic upgrade head` from `backend`.
4. Verify head and run read-only model/dashboard checks before resuming the application. Do not use `alembic stamp head` or `create_all` to hide an unapplied migration.

The reconciliation revision refuses downgrade because removing notes or an enum label could destroy history. Use a reviewed forward repair; a backup restoration requires its own data-loss/recovery review. No automatic database reset is part of setup.

## PostgreSQL tests

`tests/db_support.py` permits only local PostgreSQL hosts and database names beginning with `paysure_test`. The fixture sets the application URL from that validated test URL, never from a production `.env`. Business tests require empty application tables, migrate through Alembic and use outer transactions with savepoints around service commits. They never call `create_all` or truncate existing records.

Migration tests create randomly named databases, then drop only those databases. The local test role needs CREATEDB. The prior-schema fixture is reflected from revision `c3d4e5f6a7b8` before introducing new ORM fields. It contains three user roles, a funded invoice, submitted milestone, live dispute, captured payment, funded escrow, wallet/transaction and accepted application. The tests compare all original columns/rows before and after upgrade, verify exact decimal amounts, write/read the new notes/state, and execute both dashboard queries. Metadata comparison covers columns, types, nullability, defaults, indexes, foreign keys and uniqueness; separate checks cover enum labels and expected named check constraints.

Six migration checks cover empty installation, populated upgrade, duplicates with no data loss, missing uniqueness repair, HTTP dashboard compatibility, and already patched submission notes/repeated deployment.

Password compatibility uses synthetic golden hashes from Passlib 1.7.4/bcrypt 4.0.1. The current test install contains neither Passlib nor a hidden bcrypt downgrade. Direct bcrypt 5 verifies historical 2a/2b/2y hashes, including old 72-byte truncation behavior. New passwords reject NUL and UTF-8 encodings above 72 bytes. Clerk still supplies HTTP authentication; this does not add a password-login endpoint.

## CI outcomes and remaining defects

`.github/workflows/ci.yml` defines separate named jobs/matrix entries:

| Check | What fails the check |
|---|---|
| Migration infrastructure | Install/lock drift, migrations, preservation/schema assertions, packaging, installed-backend smoke |
| Application and security | Legacy business regression or real-verifier/authentication test failures |
| Financial contract regressions | Any failed repaired conservation contract; no expected-failure allowances |
| Frontend | Clean install, configuration contracts, lint errors/warnings, production build failure |
| Dependencies | Any known advisory in runtime/provider/dev packages, or scanner/network failure |

The original F09 expected-failure allowances were retired in milestone 4. These conservation contracts are now ordinary mandatory passing tests. The historical milestone 2 results below describe that earlier checkpoint only; final results are in docs/evidence/milestone-10-backend-tests.txt. External release blockers remain in docs/release-checklist.md.

Frontend lint repairs include the missing admin transaction state, component/hook export separation, correct memo dependencies, identity-keyed profile state, unused imports and safe DOM particle removal. ESLint 10 understands JSX references natively. Specific asynchronous network effects carry a one-line explanation/suppression for the hooks compiler's synchronous-state heuristic; the rule remains enabled globally. No blanket lint disable or CI continue-on-error hides failures.

## Local verification, 7 October 2026

- PostgreSQL 18.4: **181 passed, 2 expected failures** across the full backend suite, including six migration checks and all milestone 1 security regressions. No infrastructure failures.
- Clean locked dependency install and dependency consistency check: passed. Core-only hashed requirements and built wheel installation: passed; migrated model queries, installed Uvicorn startup, HTTP health and unauthenticated 401: passed.
- Wheel and source archive build: passed using locked setuptools 83.0.0 and wheel 0.48.0.
- `npm ci`, frontend configuration tests, full lint and production build: see the adjacent [evidence summary](evidence/milestone-2-validation.json).
- Dependency advisory results: [register](dependency-advisories.md), with raw snapshots retained in `docs/evidence/`.
- Prior migration byte preservation and `git diff --check`: passed.

Limits: GitHub-hosted execution and Docker Compose startup are **UNVERIFIED** locally (the host has no Compose plugin). PostgreSQL migration/startup checks used an isolated native 18.4 server instead. CI uses the official PostgreSQL image. The browser's actual Clerk tenant/MFA configuration and provider network behavior remain UNVERIFIED; tests use synthetic users and transport doubles. Starlette currently warns that its httpx test transport is deprecated; it remains supported and pinned, with no current advisory. Build output still warns about a large JavaScript bundle. Neither warning is suppressed or reported as a test failure. npm 12 also reports a blocked install script on the older @clerk/shared version nested under @clerk/themes; clean install/build/tests pass without allowing that script. No lifecycle-script permission was broadened.
