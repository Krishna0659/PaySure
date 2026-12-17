# Recovery drill

The queue experiment created a custom-format dump, wrote a marker after the dump, created a second database in the same isolated cluster, restored with exit-on-error and repeated the posting checks. Elapsed creation through verification was **6.076 seconds** in the first run and **5.442 seconds** in the fresh-cluster repeat. All 1,200 completed jobs and 2,400 legs passed the checks. The later marker was absent. The recovery boundary is the dump snapshot. This does not establish time-based RPO, host recovery time or an encrypted application restore.

```mermaid
flowchart TD
  A[Crash] --> B{Durable state}
  B -->|Leased work| C[Wait for expiry and reclaim]
  C --> D[Reject stale attempt]
  B -->|Sending or unknown| E[Query provider by original identity]
  E --> F{Evidence matches}
  F -->|Yes| G[Apply once]
  F -->|No| H[Keep reserved and investigate]
```

## Staging acceptance procedure

1. Provision a new isolated network and fresh secrets. Leave all financial flags false. Use the migration profile in infra/deploy/compose.yaml with owner access only for migrations. Apply infra/application-role.sql and use a separate restricted runtime login. Verify journal UPDATE, DELETE and TRUNCATE are denied.
2. Verify TLS hostname, chain, origins, proxy headers, CSP and secret mounts. Kill a worker after a committed claim and again after simulated provider acceptance. Require no second settlement create.
3. Schedule scripts/encrypted_backup.py with an externally held key and separate backup storage. Record success timestamps and test missed-backup alerts. Authenticate a copy and restore to a fresh paysure_restore_ database. Verify tampering fails before any restore.
4. Reapply grants, compare migration revision, counts, journal totals, disputes, inbox leases, pending settlements and reconciliation issues. Establish the newest verified committed marker. Record full elapsed service restoration and the interval to the last recovered marker. Keep egress blocked during replay.

These staging steps, key custody, offsite scheduling and on-call delivery remain unverified.
