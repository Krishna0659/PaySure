# Transaction and lock boundaries

The session factory leaves isolation at the database default. Verify SHOW transaction_isolation in staging. PostgreSQL typically uses READ COMMITTED, so refresh stale ORM objects after acquiring a lock. Nested atomic_command calls flush into the outer transaction. Only the outer scope retries SQLSTATE 40001 or 40P01, up to three attempts. Never retry provider creation on those grounds.

```mermaid
flowchart TD
  A[Authorized command] --> B[Lock invoice and reload state]
  B --> C[Validate freeze and remaining funds]
  C --> D[Lock operation key and sorted accounts]
  D --> E[Write journal and durable events]
  E --> F{Constraints pass}
  F -->|Yes| G[Commit together]
  F -->|No| H[Roll back together]
```

Settlement reservation also locks the user after the invoice. The initial candidate scan has no authority. prepare_dispatch locks the invoice, refreshes the intent and commits sending before transport. Only a reserved intent can move forward. Multiple lanes may select the same candidate. Remaining collisions cost lock time. Scanning 16 entries mitigates one blocked head but a fully blocked window can still starve later entries.

The automatic job locks its job row before the invoice. Acknowledgement locks notification then job. Avoid adding paths that lock an invoice and then wait for the same running job. Concurrent edits across these orders require controlled interleaving tests. Inspect pg_blocking_pids and pg_stat_database.deadlocks. Retry exhaustion must surface, never silently release contested funds.

A session advisory lock coordinates reconciliation on a dedicated autocommit connection. The database timestamp gate survives process restarts and excludes sequential polls for five minutes. Use direct connections or session pooling. A lost lock connection during transport can allow overlap after the gate expires. Reconciliation must remain repeatable and may never create a charge.
