# PaySure sandbox engineering report

[Run 50021024526](https://github.com/Krishna0659/PaySure/actions/runs/50021024526) passed all eight jobs at f3a9b24. The locked regression count was **356 passed** versus **333** on the original source. Both dependency audits, the browser journey, frontend checks and isolated HTTP lab passed. The subsequent browser test edit explicitly waits for both sides of the assignment handoff. No changes were made to main.

The earlier [benchmark revision 6af3545](https://github.com/Krishna0659/PaySure/actions/runs/50020689790) passed 356 backend tests in three disjoint suites (348 application/security, six migration, two financial regressions). The same workflow reproduced 333 passes from main 942a9d7. Both dependency scans, the frontend build and the HTTP lab passed. Its browser test timed out fetching the assignment button. The journey now waits for submission and assignment acknowledgments before changing users. Check the [branch workflow](https://github.com/Krishna0659/PaySure/actions?query=branch%3Asandbox%2Ftransactional-reliability) for the current commit.

This work uses synthetic data and isolated adapters. No real credentials, payments, provider approvals, production deployment or custody authorization. Operations stay disabled by default. An independent security review and all [release blockers](release-checklist.md) remain required.

## Changes and evidence

| Scope | Implementation | Evidence |
|---|---|---|
| Worker lanes | Bounded role selection, stop between items, DB lock and time gate | One, two and four real Linux processes and separate scheduler races |
| Settlement | Recheck scope before sending and applying results. Validate reversal totals. Seek through 128 IDs per reconciliation page | Lost-response, crash after simulated acceptance, delayed failure, throttling, scope rotation and reversal tests |
| Accounting | Preserve invoice lock, immutable integer-paise postings, role restrictions and dispute freezes | Competing approvals, repeated releases, dispute versus automatic release and reviewed refund versus release |
| PostgreSQL | Migration d6e7f8a9b0c1 and matching readiness revision, partial active inbox index, stable ID tie-breaker | [Measured plans, HTTP and worker performance](PERFORMANCE_REPORT.md) |
| Operations | Request IDs, HTTP timing, rejected command logs, pool and queue gauges, alert thresholds | [Response procedures](WORKER_SCALING.md) |
| Recovery | Authenticated restore via stdin, dedicated timer and credential files, protected archive directory | [Recovery drill](RECOVERY_DRILL.md) |
| Staging | Fresh service database, TLS proxy certificate checks, protected route and fail-closed provider callback | [Aggregate results](evidence/transaction-lab.txt) |
| Dependency controls | Independent npm and Python gates, updated locks and hashed exports | Both gates passed after remediation. Keep both enabled |

## Reproduction and failure history

Run CI on a test branch with no account or provider credentials. The baseline checkout is pinned to 942a9d7 on the sandbox branch. For local backend testing use Python 3.13.11 and a disposable PostgreSQL 18 database named paysure_test on loopback. Set TEST_DATABASE_URL and DATABASE_URL to that database, PG_BIN to the matching client directory and SECRET_KEY to a test-only value. In backend run `uv sync --frozen --all-extras --group dev` and `uv run --frozen --all-extras --group dev pytest -q -ra`. Never point fixtures at application data.

- Historical main CI failed Python setup and npm engine selection. Ubuntu 24.04 and separate dependency jobs restored execution.
- The first local run passed 346 and failed two tests. Handling connection-bound sessions and Windows PostgreSQL paths fixed the failures. All 348 then passed locally on PostgreSQL 16.11 with alternate cached dependencies. The locked Linux run is authoritative. FastAPI emits one Starlette test-client deprecation warning per suite.
- Initial advisory scans found 47 Python advisories across six packages and nine affected JavaScript packages. Updated the Python build backend range and both dependency locks. No advisory exclusions were added.
- The browser fixture originally assigned a redacted SQLAlchemy URL to the connection pool. It now uses the actual temporary URL only in memory. The test runner keeps identities and deterministic provider responses outside the deployed package.
- The synthetic SQL harness previously timed out during Windows initialization. A later clean run completed. The numbers in the SQL microbenchmark are distinct from the real application results.

Read [transaction boundaries](CONCURRENCY_MODEL.md), [financial contracts](FINANCIAL_INVARIANTS.md) and [engineering tradeoffs](ENGINEERING_TRADEOFFS.md) before increasing worker counts.
