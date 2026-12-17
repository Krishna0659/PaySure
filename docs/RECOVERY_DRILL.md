# Recovery drill

## Encrypted application recovery

[GitHub Actions run 50021024526](evidence/recovery-and-load.txt) exercised scripts/scheduled_backup.py on a fresh PostgreSQL 18.4 database with local credentials supplied through private files. The Linux runner validated both systemd units and calculated the next three activations at 02:00 UTC daily. It invoked the entry point directly. The timer was not installed on a persistent host.

| Measurement | Result |
|---|---:|
| Encrypted dump job, archive operation | 0.079 s |
| Authenticated restore operation | 0.105 s |
| Create target, restore and compare | 0.165 s |
| Tables / fixture rows preserved | 34 / 10 |
| Missing fixture rows / drift in paise | 0 / 0 |

The last pre-snapshot fixture commit was approximately 0.288 seconds old at drill start. A deliberate post-snapshot commit was absent after restore. The test reclaimed an expired lease, rejected journal deletion and detected archive tampering. This verifies the snapshot boundary. The age is not a guaranteed RPO. A daily schedule can lose almost a day of writes or more after a missed run. Host rebuild, provider resynchronization, offsite key retrieval and resuming all application traffic are excluded from the measured interval.

The opt-in units in infra/deploy require a dedicated paysure-backup OS account, checkout at /opt/paysure, matching PostgreSQL clients and credentials managed outside Git. The service permits only loopback paysure_test or paysure_sandbox database names and a private output directory. Offsite copies, retention, missed-job paging and key rotation require separate operator configuration.

## Earlier synthetic drill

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

Local CI covered restricted grants, TLS headers, rejected webhook delivery, worker shutdown and encrypted restoration. Deployment-specific credentials, persistent scheduling, key custody, offsite recovery and on-call delivery remain unverified.
