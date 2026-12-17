# Worker operation

Run `python -m app.commands.worker` from backend. WORKER_CONCURRENCY defaults to 1 and accepts 1 through 8 per process. WORKER_ROLES defaults to inbox,jobs,email,settlement,reconcile. Empty or unknown names fail startup. A reconcile-only process uses one lane. Set these variables in the isolated worker environment. Keep payment gates off.

```mermaid
flowchart TD
  A[Signed event] --> B[Durable inbox]
  B --> C[Claim with SKIP LOCKED]
  C --> D[Check attempt fence]
  D --> E[Atomic business changes]
  E --> F[Notification outbox]
  F --> G[Email claim and send]
  G --> H[Record acceptance or retry]
```

```mermaid
flowchart TD
  A[Process] --> B[Bounded lanes]
  B --> C[One session per handler]
  C --> D[Process at most one item]
  D --> E{Stopping}
  E -->|No| C
  E -->|Yes| F[Report stopped]
  B --> G[Lane zero checks scheduler]
  G --> H[Advisory lock and timestamp gate]
```

Prefer a separate reconciliation process for large backlogs. A sweep seeks through pages of 128 IDs. A newly inserted lower UUID waits for the next pass. Provider calls can outlast the 90-second Compose grace period. Stop requests interrupt idle sleep and are checked between handlers and reconciliation items. No in-flight transport cancellation guarantee.

The pool has five retained connections and ten overflow slots per process. Budget for all API processes and workers, plus a pinned scheduler connection within that allowance. Inspect pool_checked_out against pool_size and allow for overflow. Heartbeats count lanes, not hosts. Polling every 20 seconds can report stale during slow I/O. For queue age above 900 seconds, check role coverage, provider health, attempts and quarantines. For any imbalance pause operations, retain evidence and escalate to finance and engineering. Resolve unknown settlements by scoped lookup. Never clear a sending flag to force retry. Alerts are definitions only.
