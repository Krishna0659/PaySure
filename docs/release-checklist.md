# Release gates

**Decision: NO real-money launch.** Engineering controls have local evidence. The actual deployment topology and payment partner have not been certified here. Owner entries below identify the accountable role to appoint, not a person who has already accepted responsibility.

| Gate | Current result | Evidence required or available | Accountable role |
|---|---|---|---|
| Strict identity and authorization | Implemented, local tests | Clerk verifier, role/ownership tests; actual tenant session/MFA configuration still needs staging check | Security owner |
| Financial invariants and migrations | Implemented, local tests | Migrated PostgreSQL JUnit, previous-schema preservation, direct DB immutability/conservation, controlled races | Backend owner |
| Dependency baseline | Local scans clear | Locked clean installs; zero local pip/npm advisories at report date; rerun on release commit | Engineering owner |
| Real sandbox integration | UNVERIFIED blocker | Actual Razorpay TEST capture, webhook, Route linked account, refund, transfer, reversal and lost-response recovery with sanitized provider references | Payments owner and partner |
| Custody and holding permission | UNAPPROVED blocker | Written partner/legal operating model for custody, funding, settlement timing, holding limits, refunds, chargebacks and reusable balances | Legal and payment partner |
| Settlement reconciliation completeness | PARTIAL blocker | Payment/intent evidence checks exist. Actual settlement reports, fees, taxes, chargebacks and reviewed compensating repair commands require end-to-end certification | Finance operations |
| Commercial and tax documents | PARTIAL blocker | Versioned gross/net/fee terms exist. Approved GST/TDS treatment and generated legally valid invoices/credit notes are not delivered | Accountant and legal |
| Contract and adjudication policy | UNAPPROVED blocker | Approved acceptance language, notice/evidence/revision deadlines, appeal handling and staffed overdue-case escalation | Legal and customer operations |
| Privacy and retention | PARTIAL blocker | Export/closure controls exist. Approved retention periods, DPDP process, deletion across backups/provider systems and access-request staffing needed | Privacy owner |
| Actual staging topology | UNVERIFIED blocker | Deploy Compose or approved equivalent; verify restricted runtime role, TLS/CSP, exact origins/proxies, worker restart and real provider sessions | Platform owner |
| Recovery and monitoring in deployment | PARTIAL blocker | Local encrypted restore and worker recovery passed. Offsite backup schedule, key recovery, production-size RTO/RPO, paging and on-call drill needed | Platform and operations owners |
| Independent security review | UNVERIFIED blocker | Independent reviewer sign-off against final commit and actual deployment; this implementation session is not independent review | Independent security reviewer |
| Legacy money reconciliation | QUARANTINED blocker where present | Every retained unexplained legacy balance matched to provider evidence; approved audited import/compensation plan. No automatic backfill is permitted | Finance operations |
| Controlled launch approval | NOT READY | All above gates signed, zero unexplained reconciliation differences, conservative limits and rollback/incident drill. Only then enable environment gates and audited persisted control | Release owner |

No external approval references have been fabricated. Default-off money controls remain in configuration. The browser fixture explicitly enables test-owned adapters in the test server only; it cannot be deployed as the packaged `app` runtime.

## Remaining implementation and operating work in priority order

1. Obtain partner operating-model decision and legal approval; large, external dependency.
2. Certify actual Route/refund/reversal integration and beneficiary fields in the provider TEST environment; large.
3. Complete provider settlement/fee/tax report ingestion and audited reconciliation repair commands; large.
4. Implement approved fiscal invoice/credit-note generation and tax rules; large after accounting decision.
5. Deploy staging with managed secrets, strict runtime roles, TLS, CSP and exact proxy trust; medium.
6. Connect alerts to named on-call owners and rehearse pause/investigate/resume; medium.
7. Schedule encrypted offsite backups and repeat restore at production-like scale; medium.
8. Approve privacy/contract/retention and dispute staffing policies; large, external dependency.
9. Independently review security, financial commands, provider adapter and deployment; large.
10. Reconcile any real legacy data without deleting history, then run a limited launch review; large, data-dependent.
