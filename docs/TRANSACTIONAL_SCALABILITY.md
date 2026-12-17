# PaySure sandbox engineering report

Source comparison on 17 December 2026 found only a README deletion between local f3732b1 and GitHub main 942a9d7. No changes to the live service, provider credentials, schemas or money defaults. This prototype has no custodian approval.

## Evidence and limits

The historical milestone 5, 7 and 10 reports record 275, 287 and 333 passes respectively. The last text artifact records one warning. Those are separate snapshots. [Main CI run](https://github.com/Krishna0659/PaySure/actions/runs/49171295852) failed at Python setup for all backend jobs. The dependency job reported Python 3.13.11 unavailable on Ubuntu 26.04 and a failed JS gate. The runner is now pinned to Ubuntu 24.04 pending validation. No clean current application baseline. Local Python 3.11 lacks pytest, the 3.13 launcher target is absent and offline packages are incomplete.

| Area | Changes | Verification |
|---|---|---|
| commands/worker.py | bounded lanes, queue selection, DB election, interruptible idle | [Process smoke](evidence/worker-smoke.txt) and [SQL election](evidence/scheduler-lab.txt) separately |
| services/provider_settlement.py | scope checks, status/amount checks, bounded discovery, paged reconciliation | integration tests pending |
| core/http_controls.py, core/policy.py, services/operations.py | server request ID, timings, failed-command log events, pool and queue gauges, one alarm snapshot per resume request | static checks only |
| infra/deploy | alerts and worker grace period | delivery and restart pending |
| tests/test_worker_scaling.py, test_allocation_races.py | scope, restart, throttling, reversal, competing allocation commands | unexecuted |
| tests/browser_server.py and scripts/invoices.k6.js | test-only aggregate snapshot, separate creation and rejection runs | k6 unavailable |
| scripts/queue_lab.py, scheduler_lab.py, worker_smoke.py | disposable SQL laboratory and process verification | [Measurements](PERFORMANCE_REPORT.md) |

The combined PostgreSQL repeat finished with 349.24, 496.37 and 506.43 synthetic claims per second at one, two and four clients. All six samples across both trials passed the simplified posting checks. SQL election returned one winner per group and blocked immediate repetition. The fake-handler process smoke verified timeout isolation and graceful stop. Python compilation, JavaScript syntax and Git whitespace checks passed. No external provider, independent audit, full migration, actual API load or system-wide recovery result is claimed.

## Release checks

Use a clean disposable PostgreSQL 18 test instance with a local paysure_test database and no provider secrets. From backend run `uv sync --frozen --all-extras --group dev` then `uv run --frozen --all-extras --group dev pytest -q -ra`. Compare both revisions with the same dependencies. Preserve failures and counts. Repeat the dependency gates in .github/workflows/ci.yml, including npm audit at low severity. Do not bypass either gate.

Read [financial rules](FINANCIAL_INVARIANTS.md), [locks](CONCURRENCY_MODEL.md), [workers](WORKER_SCALING.md), [recovery](RECOVERY_DRILL.md) and [tradeoffs](ENGINEERING_TRADEOFFS.md). The [release checklist](release-checklist.md) remains controlling for any deployment. No live traffic or funds authorized.
