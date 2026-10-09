# Milestone 10: operational controls and release evidence

## Deployment contract

`infra/deploy/compose.yaml` describes PostgreSQL 18.4, a separate migration command, two API processes, a durable worker, and TLS-terminating nginx serving the frontend. PostgreSQL provides both shared quotas and chat pub/sub. Build inputs are locked. The application database login must be a non-owner member of `paysure_app`; execute `infra/application-role.sql` after migrations as the owner. Give the runtime login no schema CREATE, role administration, superuser, replication or bypass-RLS privileges. Secrets live in mounted `/run/secrets` files; do not put database/provider credentials in the frontend build.

Provision `infra/deploy/secrets/` outside version control and copy `runtime.env.example` to `runtime.env`. Set exact hosts, origins, Clerk instance and trusted proxy subnet. Supply frontend public build variables through Compose `.env` (only the Clerk publishable key). Run `docker compose -f infra/deploy/compose.yaml --profile migration run --rm migrate`, apply grants, then `up --build -d api worker frontend`. API readiness validates schema head and, in production, rejects an owner/superuser connection. `/health` is only liveness. `/ready` does not certify money launch. nginx overwrites forwarded client IP; only the isolated reverse-proxy subnet is trusted. Do not expose API/DB ports publicly. Restrict egress to required identity/payment/email endpoints in deployment infrastructure.

The reference topology has NOT been deployed here: Docker Compose, managed TLS, actual Clerk/Razorpay/SendGrid credentials, partner approval and staging resources are absent. Its CSP is explicit and must be tested against the actual configured provider domains before launch. Do not widen it to `*` to silence errors. External font/CDN resources are not guaranteed available.

## Incident and observability contract

`POST /api/v1/admin/operations/money` requires an active admin with recent MFA and a ticket reason. `{"enabled":false,"reason":"INC-123 investigate unexplained difference"}` persists an audited global stop. Financial commands hold a shared gate lock through commit; a pause waits for already-admitted transactions. A provider request already sent cannot be recalled: investigate its persisted intent and reconcile its outcome. Production starts disabled if the persisted gate is absent. Environment/partner approvals and the persistent gate must all permit movement. Resume rejects accounting/reconciliation alarms. Provider reads and investigation remain available while money creation/release/reservation are paused.

`GET /api/v1/admin/operations/metrics` exposes counts only, behind MFA. Alert immediately on nonzero unbalanced operations, negative protected accounts, open reconciliation differences, inbox quarantines, risk holds or unexpected privilege events. Alert within five minutes on provider intents older than 30 minutes, failed/bounced notifications, failed jobs, and no worker heartbeat for 90 seconds. `infra/deploy/alerts.json` records thresholds and role owners. Wire the endpoint through an authenticated monitoring agent or a private deployment exporter; external alert routing/on-call acknowledgement is UNVERIFIED. Do not log authorization headers, URL credentials, message bodies, raw provider errors or SQL parameters. Worker/inbox error records contain exception class names only.

Rollback means stop new movement, stop workers, preserve the DB and deploy a compatible previous application image only after schema compatibility review. Financial migrations intentionally refuse destructive downgrade. Restore into a fresh database, reconcile provider effects since the snapshot, and reopen only after an audited review; never overwrite live financial history with yesterday's balances. Unknown provider attempts stay reserved and are retrieved before any retry.

## Backup and restore

`scripts/encrypted_backup.py` streams `pg_dump` into AES-256-GCM authenticated encryption. A separate 32-byte secret key file must have mode 0600 and be held in managed storage separate from archives. Authenticate an archive fully before restoring. Restore refuses nonlocal/non-`paysure_restore_*` targets and nonempty databases. Temporary plaintext during restore has mode 0600 and is removed after use. Provider credentials never appear in command arguments or errors.

Run backup daily into encrypted, access-restricted offsite storage with object versioning and approved retention. Deployment owner must implement scheduling, key rotation/escrow and restore access, and test a monthly offsite recovery. Proposed targets: RPO <=24h for DB snapshot (provider reconciliation required for later effects), RTO <=15 minutes for the tested small fixture. These are test targets, not a promise for production data volume. The release evidence includes the actual isolated local drill; offsite durability, production scale and deployed scheduling remain UNVERIFIED.

## Release decision

Live launch remains BLOCKED until the release checklist has external approval evidence and actual staging topology/provider tests. Local fixture tests cannot certify RBI/payment-partner permission, bank credit, tax/privacy policy, incident staffing, provider fee/settlement-report reconciliation or independent security review.
