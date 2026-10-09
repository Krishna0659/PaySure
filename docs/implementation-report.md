# PaySure consolidated implementation report

Prepared for the repository owner by Codex on 8 October 2026. Implementation checkpoint 6a06458, branch codex/security-financial-hardening. Original audited commit 49f5f285c004ae7d85659c089146eaf5ff135c12.

**Decision: NO real-money launch today.** The implementation closes the demonstrated identity, authorization, synthetic-money, migration and atomic-accounting defects and adds recoverable workflows. Milestones 1–10 now have code and local evidence, but milestone 8 and the deployed acceptance portion of milestone 10 are not complete. External approvals and several settlement/compliance capabilities remain explicit blockers.

The final migrated PostgreSQL suite has 333 passing cases with no expected failures. Seven frontend unit tests, lint, production build and seven Chromium journey scenarios pass. A separate clean locked environment also passed the full regression suite. Local pip-audit and npm audit report zero known vulnerabilities. One Starlette/httpx deprecation warning remains; it does not require an undeclared compatibility install.

## Product promise and trust boundary

PaySure serves India-first freelance clients and freelancers who need milestone payment protection. The intended promise is that funding exists before work starts, only approved or fairly adjudicated milestones receive allocations, and neither party can bypass the other party’s rights. The journal is authoritative for internal money. A journal entitlement is not evidence that a bank has credited the recipient. The approved payment partner must control any real custody and settlement arrangement.

Clients own their funding decisions, choose eligible applicants and review delivery. Assigned freelancers submit and revise work. Admins need recent MFA and may adjudicate within the case policy; they cannot mint synthetic money or use ordinary profile updates to grant privileges. Workers act only through persisted, version-checked, locked commands. Identity provider configuration, external provider evidence, audited privileged operations and a reconciled immutable journal remain essential trust assumptions.

## Milestone results

| Step | Result |
|---|---|
| 1 Identity and unsafe money entry points | IMPLEMENTED AND LOCALLY VERIFIED |
| 2 Database dependency and CI baseline | IMPLEMENTED AND LOCALLY VERIFIED |
| 3 Ownership and explicit transitions | IMPLEMENTED AND LOCALLY VERIFIED |
| 4 Atomic financial accounting | IMPLEMENTED AND LOCALLY VERIFIED |
| 5 Recoverable checkout capture and webhook processing | IMPLEMENTED AND LOCALLY VERIFIED |
| 6 Disputes cancellation and partial settlement | IMPLEMENTED LOCALLY WITH POLICY GATES |
| 7 Durable deadlines and notifications | IMPLEMENTED AND LOCALLY VERIFIED |
| 8 Provider settlement refunds and reconciliation | PARTIAL WITH LIVE OPERATIONS BLOCKED |
| 9 Trustworthy user flows and account protection | IMPLEMENTED LOCALLY WITH EXTERNAL GATES |
| 10 Deployment recovery and release evidence | LOCAL EVIDENCE COMPLETE STAGING NOT APPROVED |

## Milestone 1 Identity and unsafe money entry points

IMPLEMENTED AND LOCALLY VERIFIED.

Application authentication accepts only configured Clerk v2 RS256 sessions from a fixed issuer and JWKS URL. The verifier enforces signature, subject, issuer, expiration, applicable audience/authorized party and time claims. Its key cache expires and refreshes under a cooldown. Test identities live in dependency overrides or test-owned signed-key fixtures. Email alone cannot link accounts; disabled identities are rejected over HTTP, WebSockets and linking paths.

Only client/freelancer onboarding is allowed. Completion is server controlled, locked fields cannot be reset or assigned admin, and a controlled bootstrap emits an audit event. Admin actions require recent MFA. Synthetic deposits and mock Razorpay fallback are removed; missing payment configuration fails closed. Live money starts disabled.

Evidence: backend/app/core/security.py:138; backend/app/core/money.py:8; backend/tests/test_milestone1_security.py:82.

Actual Clerk tenant configuration, partner operating-model approval and privileged-account enrollment remain external launch gates.

## Milestone 2 Database dependency and CI baseline

IMPLEMENTED AND LOCALLY VERIFIED.

Forward-only migrations add submission notes, the resolved dispute state, application uniqueness and model constraints. Duplicate legacy applications abort with actionable diagnostics before a constraint is added; no financial rows are discarded. Empty PostgreSQL installation and representative previous-schema upgrades compare ORM metadata and preserve seeded records.

Python 3.13 dependencies are grouped and locked with hashed exports. Direct bcrypt 5 retains supported historic bcrypt hashes; no hidden Passlib downgrade is installed. React/Vite dependencies, environment names, package metadata, frontend lint/build and CI are aligned. Unused Resend was removed. CI separates migration infrastructure, application/security and repaired financial contracts.

Evidence: backend/tests/test_migrations.py:19; backend/tests/test_password_compatibility.py:1; backend/pyproject.toml:1; .github/workflows/ci.yml:1.

The clean local locked install passes the full suite. Remote GitHub CI execution is UNVERIFIED; CI configuration is provided, not reported as having run remotely.

## Milestone 3 Ownership and explicit transitions

IMPLEMENTED AND LOCALLY VERIFIED.

Routes and business commands share authoritative database role/participant checks. Invoice-first row locking serializes nested state changes. Strict input schemas reject privileged fields and unexpected data. Public marketplace responses use a narrow allowlist rather than private invoice serialization. Funded terms and assignments are binding; supported amendments require both parties.

Only eligible freelancers apply to funded unassigned projects. Acceptance selects a single freelancer and rejects competitors in one locked transaction. GET business sessions are read-only. Request-triggered auto-approval was disabled; the later durable worker has its own accepted-policy contract.

Evidence: backend/app/core/policy.py:59; backend/app/schemas/invoice.py:59; backend/tests/test_milestone3_policy.py:554.

Financial amount/participant changes are deliberately not available as arbitrary funded edits. Future contract-changing amendments need a separately approved implementation.

## Milestone 4 Atomic financial accounting

IMPLEMENTED AND LOCALLY VERIFIED.

Bounded exact decimal input becomes integer paise; INR is the only supported currency. An append-only double-entry journal records signed postings, currency, references and fingerprinted idempotency keys. Deferred PostgreSQL constraints reject unbalanced commits and protected-account overdrafts; clearing/loss accounts have separate rules.

Funding, allocations and reservations share their business transaction. Consistent account/parent locks and bounded serialization/deadlock retries replace fragile balance updates. Corrections use compensating postings. Legacy values are retained in quarantine instead of becoming verified funds. Displayed balances use journal queries, and provider reservation returns are excluded from gross release totals.

Evidence: backend/app/services/accounting.py:14; backend/app/models/journal.py:1; backend/tests/test_milestone4_accounting.py:48; backend/app/services/financial_view.py:33.

Any actual legacy balance must be reconciled against external evidence before an audited import or correction. No blanket backfill or production reconciliation has been performed.

## Milestone 5 Recoverable checkout capture and webhook processing

IMPLEMENTED AND LOCALLY VERIFIED.

Payment attempts persist before network requests. Orders derive payer, amount, currency and invoice from server state. Checkout binds the stored order to constant-time HMAC verification and authenticated provider capture evidence. One provider payment cannot fund multiple obligations; invalid replays cannot downgrade a captured record.

A durable signed raw-body webhook inbox acknowledges only accepted records. Scoped event IDs and journal business keys deduplicate different events describing one capture. Leases, retries, backoff and quarantine retain failed work. Provider requests run outside database transactions, and lost order responses are reconciled before creating anything again.

Evidence: backend/app/services/payment_service.py:91; backend/app/services/payment_inbox.py:14; backend/tests/test_milestone5_payments.py:97.

Four controlled callback/webhook schedules pass. Real Razorpay TEST credentials and recorded external integration results are absent; test-owned transport evidence is not provider certification.

## Milestone 6 Disputes cancellation and partial settlement

IMPLEMENTED LOCALLY WITH POLICY GATES.

Both dispute entry points create a visible case and freeze its allocation atomically. Both parties can submit evidence. Immutable decisions record adjudicator, reason, evidence, complete release/refund allocation and operation key. Appeals append history without reopening a paid obligation. Dispute opening and release serialize with one valid outcome.

Draft/sent cancellation, funded-unassigned refunds, mutual active exits and adjudicated contested exits conserve funds. Submitted work cannot be confiscated unilaterally. A INR 40 refund from INR 100 leaves INR 60 for other milestones. Versioned submissions, limited revisions, abandonment notices, evidence windows and overdue-case escalation are represented.

Evidence: backend/app/services/settlement_service.py:50; backend/app/services/dispute_service.py:52; backend/tests/test_milestone6_settlements.py:37; backend/tests/test_milestone10_operations.py:183.

Deadline values are explicit defaults, not externally approved legal terms. Staffed adjudication, appeal handling and binding contractual approval remain launch blockers.

## Milestone 7 Durable deadlines and notifications

IMPLEMENTED AND LOCALLY VERIFIED.

Optional automatic approval requires versioned acceptance by both parties. Its 24-hour clock starts only when the client explicitly acknowledges the submission notification in the app; queued or provider-accepted email cannot start it. Persistent jobs claim atomically, lease, recover, retry and fence stale workers.

Execution rechecks submission version, state, deadline, dispute freeze, accepted policy and funds inside settlement. Failure rolls approval back. A transactional outbox uses escaped SendGrid templates and visible retries. Signed delivery/bounce evidence is deduplicated and retained; delivery and in-app read remain distinct. A killed worker lease was reclaimed in a separate process test.

Evidence: backend/app/services/durable_work.py:84; backend/app/services/email_events.py:14; backend/tests/test_milestone7_workers.py:44; backend/tests/test_milestone10_operations.py:267.

Actual SendGrid delivery, sender domain setup and production job scheduling/alert routing are UNVERIFIED. Unknown delivery never silently starts a contractual deadline.

## Milestone 8 Provider settlement refunds and reconciliation

PARTIAL WITH LIVE OPERATIONS BLOCKED.

The Route adapter supports provider-held beneficiary references, verification/cooling-off checks, MFA, limits and risk holds. Persistent transfer/refund intents reserve project-specific entitlement and distinguish reserved, sending, pending, unknown, succeeded, failed and reversed outcomes. A timeout preserves the reservation; reconciliation retrieves the original operation before retry.

Original-source partial refunds and compensating reversals have local transport tests. Provider completion is explicitly distinct from bank credit. Scheduled payment/intent reconciliation flags mismatches, fees/tax differences and unmatched events. Chargeback intake applies holds and requires an approved loss-account policy.

Evidence: backend/app/services/provider_adapter.py:13; backend/app/services/provider_settlement.py:49; backend/tests/test_milestone8_provider.py:49.

Partner operating model and actual KYC/Route field semantics are unapproved. Real TEST integration, bank-settlement reports, comprehensive fee/tax reconciliation, transfer-reversal orchestration certification and audited repair commands remain incomplete launch gates.

## Milestone 9 Trustworthy user flows and account protection

IMPLEMENTED LOCALLY WITH EXTERNAL GATES.

Three focused commits cover transaction UX (f96c9e4), communication (02fc131) and account lifecycle (1a78237). Atomic invoice-with-milestones creation preserves input on failure. Checkout waits for server confirmation. Balances separate escrow, earned/refund entitlement, reservations and provider outcomes. Reviews are explicitly client-to-freelancer only; Account/Profile/Settings actions now lead to working account screens.

Chat authenticates without URL tokens, validates message/link size/protocol, revalidates accounts/sessions, enforces shared quotas and uses PostgreSQL pub/sub. Two separate processes received the same committed message. MFA-protected export and closure preserve unsettled obligations; pseudonymization requires an approved elapsed retention period and audit trail. Versioned commercial terms store gross/net/fee values with unapproved tax rules clearly marked.

Evidence: frontend/tests/browser/journey.mjs:1; backend/app/services/account_lifecycle.py:40; backend/tests/test_milestone10_multiprocess_chat.py:11; backend/tests/test_milestone9_transactions.py:1.

The seven browser journeys use actual Chromium and production components with isolated test identity/provider boundaries. Real external SSO/hosted checkout, approved privacy retention, fiscal documents and credit notes remain unverified or incomplete.

## Milestone 10 Deployment recovery and release evidence

LOCAL EVIDENCE COMPLETE STAGING NOT APPROVED.

Production configuration rejects debug, wildcard origin/host/proxy trust, missing shared limits, missing persisted money control and incompatible provider environments. Live enablement requires recorded partner/privacy/tax/contract approvals. Shared quotas fail closed on dependency outage; security headers, explicit OpenAPI visibility, readiness and graceful worker shutdown are implemented.

The reference API/worker/PostgreSQL/nginx topology uses secret files, TLS termination and a restricted application database role. Audited incident controls stop new movement while read-only reconciliation remains possible. Metrics cover journal invariants, escrow drift, reconciliation, aged operations, failed/bounced notices, failed jobs, risk holds and worker health. AES-256-GCM backups authenticate before isolated restore and refuse nonempty targets.

Evidence: backend/app/core/config.py:82; backend/app/services/operations.py:24; scripts/encrypted_backup.py:88; backend/tests/test_milestone10_recovery.py:45; infra/deploy/compose.yaml:1.

Actual staging deployment, managed TLS/CSP/provider integration, offsite backup scheduling, production-volume recovery, on-call routing and independent security review remain UNVERIFIED. No controlled live launch is approved.

## Verification results and limits

Backend: 333 passed against migrated PostgreSQL 18.4. Raw result: docs/evidence/milestone-10-backend-results.xml. The isolated clean install used Python 3.13.11 and the committed uv lock, installed 80 packages and required no hidden compatibility changes. See milestone-10-clean-install.txt and milestone-10-clean-tests.txt; the final hardening run also used that clean interpreter.

Migration checks create an empty schema and upgrade a representative previous schema containing users, funded invoices, milestones and disputes. They compare column/enum/check/unique constraints to the ORM and verify preserved data. Financial tests never conceal missing migrations with create_all.

Concurrency and failure evidence covers four callback/webhook race schedules, concurrent application acceptance, concurrent protected-account spending, both dispute/release orderings, provider timeouts and response loss, duplicate/reordered events, killed uncommitted journal writes, killed claimed jobs, dependency outage and cross-process chat. A fixture load of 40 financial commands across eight threads completed with zero drift. This is a correctness exercise, not a production capacity benchmark.

Recovery: encrypted dump 0.043 seconds; isolated restore 0.058 seconds; 34 tables compared and 10 seeded rows preserved. Fixture data loss: zero rows. Journal drift: zero paise. Immutable triggers remained effective, a worker lease was reclaimed, and tampering was rejected. Production RTO/RPO, offsite retention, key recovery and backup scheduling remain UNVERIFIED.

Browser: rejected creation retained inputs; valid creation and capture displayed INR 100; application acceptance assigned the freelancer; submission, client approval and release displayed INR 100 earned and zero escrow; profile/export/blocked closure worked; missing Route approval surfaced an actionable failure; admin reporting and refused premature closure worked. These runs found and fixed the CSS reset overriding sidebar spacing, completed status labelled Draft, expired ORM responses serializing as empty objects, and the frontend ignoring string-valued backend errors.

Dependency and build evidence: docs/evidence/milestone-10-python-audit.json, milestone-10-npm-audit.json, milestone-10-frontend-tests.txt, milestone-10-frontend-lint.txt and milestone-10-frontend-build.txt. No advisory exception was needed. Remote CI is UNVERIFIED; the checked-in workflow has not been executed by GitHub in this session.

## Changes in the original audit findings

All 35 findings are mapped below. Locally verified means the relevant implementation and successor tests pass; it is not an independent production-security certification. Original source references remain tied to the audited baseline. The companion evidence report maps all 78 original parameterized checks, including replaced contracts.

| Finding | Current result |
|---|---|
| F01 Unsigned authentication tokens accepted in production | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F02 Caller controls JWT trust root; arbitrary issuer can impersonate admin | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F03 Any user can become administrator through profile onboarding | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F04 Production users can mint money; missing payment SDK silently enables fake capture | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F05 Arbitrary milestone approval, amount inflation and release without client consent | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F06 Valid Razorpay signature can fund another, more expensive invoice | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F07 Missing locks/idempotency cause concurrent double processing and ledger drift | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F08 Financial operations commit partially, then conceal failure | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F09 Escrow conservation, amount validation and currency arithmetic are not enforced | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F10 Disputes do not reliably freeze money or create an actionable case | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F11 Admin review can reopen resolved disputes and pay twice; decision lost | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F12 Cancellation and termination defeat payment protection; partial refunds strand other work | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F13 Fresh migrations produce an unusable application schema | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F14 Webhook acknowledgement is not a recoverable accounting protocol | PARTIAL LAUNCH BLOCKER. Actual provider integration and unmatched refund/reversal resolution need staging evidence |
| F15 Cross-project sensitive records readable by unrelated users | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F16 Auto-approval is visitor-triggered, nonrecoverable and not tied to an agreed deadline policy | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F17 No real withdrawal/payout or provider refund execution | PARTIAL LAUNCH BLOCKER. Actual Route onboarding, transfer/refund/bank settlement certification is UNVERIFIED |
| F18 Regulated custody/escrow operating model is not established | PARTIAL LAUNCH BLOCKER. Custody, permitted holding, settlement, refunds, chargebacks and reusable balance permission are not approved |
| F19 Fraud, chargeback and beneficiary-risk controls absent | PARTIAL LAUNCH BLOCKER. Risk holds/limits/loss controls exist; partner KYC mapping, fraud operations and loss policy are not approved |
| F20 No immutable money ledger or database conservation backstop | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F21 Dependency security and test-install baseline are not deployable as documented | PARTIAL LAUNCH BLOCKER. Zero advisory findings locally; remote CI execution remains UNVERIFIED |
| F22 No recovery when payment webhooks are lost, delayed or inconsistent | PARTIAL LAUNCH BLOCKER. Payment/intent reconciliation exists; provider settlement reports, fees/taxes and audited repair procedures are not certified end to end |
| F23 Dashboard/admin totals do not describe the money actually moved | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F24 Email notification paths silently fail and interpolate unescaped user content | PARTIAL LAUNCH BLOCKER. Escaped outbox/retry and signed bounce/delivery evidence tested; actual email provider delivery UNVERIFIED |
| F25 Clients can apply as freelancers; assignment is not one atomic transition | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F26 WebSocket lifecycle/abuse protections incomplete | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F27 Default rate limit not wired globally; headers and deployment protections unverified | PARTIAL LAUNCH BLOCKER. Shared API limits/headers tested; actual TLS/proxy/CSP deployment is UNVERIFIED |
| F28 No complete cancellation, inactivity, revision or dispute-timeout policy | PARTIAL LAUNCH BLOCKER. Exit/revision/evidence/escalation commands tested; binding policy and staffed adjudication SLA unapproved |
| F29 Fees, tax and legally useful invoicing absent | PARTIAL LAUNCH BLOCKER. Versioned gross/fee/net terms implemented; GST/TDS applicability, fiscal documents and credit notes require approved rules and implementation |
| F30 Privacy/account closure and retention policy absent | PARTIAL LAUNCH BLOCKER. Export/closure/pseudonymization implemented; approved retention and operational privacy process pending |
| F31 No operational detection or tested recovery for money failures | PARTIAL LAUNCH BLOCKER. Local encrypted restore and metrics tested; offsite schedule, staging recovery and alert routing UNVERIFIED |
| F32 Frontend can report success for incomplete invoice creation | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F33 Locked-role update and README frontend configuration cause runtime failures | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F34 Reviews and UI links overstate delivered functionality | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |
| F35 Documentation/package housekeeping masks the real integration baseline | IMPLEMENTED AND LOCALLY VERIFIED. No remaining instance demonstrated by the current local regression suite; independent review still required |

## Release gates and remaining work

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



## Top ten remaining priorities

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

## How to verify the implementation

Use the repository README, backend/.env.example and docs/milestone-10-operations.md. Install with uv sync --project backend --frozen --all-extras --group dev. Create an empty local paysure_test database, set TEST_DATABASE_URL, and point PG_BIN to PostgreSQL 18 pg_dump/pg_restore. Run uv run --project backend --frozen --all-extras --group dev pytest backend. Install the frontend using npm ci, then npm test, npm run lint and npm run build. The browser job in .github/workflows/ci.yml starts the isolated test API/Vite fixtures and replays frontend/tests/browser/journey.mjs.

Do not enable real money by copying browser-fixture settings. Production requires the managed integration secrets, written operating-model and legal/accounting approvals, no unexplained reconciliation differences, staging verification, and an audited persisted enablement. A pause cannot recall a provider request already sent; retain its reservation and reconcile it. Roll forward database changes and preserve financial history during recovery.

## Evidence package

The evidence and tests Word report contains the module inventory, all original check mappings, commands, measured recovery results and limitations. Machine-readable full test results and mapping are under docs/evidence. The complete audit Word report preserves the original Phase 1–5 audit and its exact baseline scope, followed by remediation context. The plain-text Word/TXT report provides the same decision and step results without technical table density.

Documentation checked for notification signature handling: Twilio SendGrid Event Webhook Security, https://www.twilio.com/docs/sendgrid/for-developers/tracking-events/getting-started-event-webhook-security-features. The implementation verifies ECDSA over timestamp plus raw body and uses immutable event IDs to deduplicate retries. No external approval is inferred from this documentation.
