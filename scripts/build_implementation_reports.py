"""Build the four user-requested Word reports from committed release evidence.
Use the bundled document runtime; render all outputs before delivery.
"""
from pathlib import Path
from collections import Counter
import json,re,subprocess,textwrap
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports';OUT.mkdir(exist_ok=True)
E=ROOT/'docs/evidence'
data=json.loads((E/'release-mapping.json').read_text())
assert all(t['status']=='PASS' for t in data['backend_tests']), 'Never publish a passing report over failures'
count=len(data['backend_tests']);restore=json.loads((E/'milestone-10-restore-drill.json').read_text())
journey=json.loads((E/'milestone-10-journey-results.json').read_text());assert all(t['status']=='PASS' for t in journey['results'])
commit=subprocess.check_output(['git','rev-parse','--short','HEAD'],cwd=ROOT,text=True).strip()

def evidence(file,pattern=None):
    lines=(ROOT/file).read_text().splitlines()
    n=next((i for i,line in enumerate(lines,1) if pattern and pattern in line),1)
    return f'{file}:{n}'

milestones=[
('1','Identity and unsafe money entry points','IMPLEMENTED AND LOCALLY VERIFIED',
 'Application authentication accepts only configured Clerk v2 RS256 sessions from a fixed issuer and JWKS URL. The verifier enforces signature, subject, issuer, expiration, applicable audience/authorized party and time claims. Its key cache expires and refreshes under a cooldown. Test identities live in dependency overrides or test-owned signed-key fixtures. Email alone cannot link accounts; disabled identities are rejected over HTTP, WebSockets and linking paths.',
 'Only client/freelancer onboarding is allowed. Completion is server controlled, locked fields cannot be reset or assigned admin, and a controlled bootstrap emits an audit event. Admin actions require recent MFA. Synthetic deposits and mock Razorpay fallback are removed; missing payment configuration fails closed. Live money starts disabled.',
 [('backend/app/core/security.py','def decode_clerk_token'),('backend/app/core/money.py','def require_money_configuration'),('backend/tests/test_milestone1_security.py','def test_T02')],
 'Actual Clerk tenant configuration, partner operating-model approval and privileged-account enrollment remain external launch gates.'),
('2','Database dependency and CI baseline','IMPLEMENTED AND LOCALLY VERIFIED',
 'Forward-only migrations add submission notes, the resolved dispute state, application uniqueness and model constraints. Duplicate legacy applications abort with actionable diagnostics before a constraint is added; no financial rows are discarded. Empty PostgreSQL installation and representative previous-schema upgrades compare ORM metadata and preserve seeded records.',
 'Python 3.13 dependencies are grouped and locked with hashed exports. Direct bcrypt 5 retains supported historic bcrypt hashes; no hidden Passlib downgrade is installed. React/Vite dependencies, environment names, package metadata, frontend lint/build and CI are aligned. Unused Resend was removed. CI separates migration infrastructure, application/security and repaired financial contracts.',
 [('backend/tests/test_migrations.py','def assert_model_compatible'),('backend/tests/test_password_compatibility.py',None),('backend/pyproject.toml',None),('.github/workflows/ci.yml',None)],
 'The clean local locked install passes the full suite. Remote GitHub CI execution is UNVERIFIED; CI configuration is provided, not reported as having run remotely.'),
('3','Ownership and explicit transitions','IMPLEMENTED AND LOCALLY VERIFIED',
 'Routes and business commands share authoritative database role/participant checks. Invoice-first row locking serializes nested state changes. Strict input schemas reject privileged fields and unexpected data. Public marketplace responses use a narrow allowlist rather than private invoice serialization. Funded terms and assignments are binding; supported amendments require both parties.',
 'Only eligible freelancers apply to funded unassigned projects. Acceptance selects a single freelancer and rejects competitors in one locked transaction. GET business sessions are read-only. Request-triggered auto-approval was disabled; the later durable worker has its own accepted-policy contract.',
 [('backend/app/core/policy.py','def authorize'),('backend/app/schemas/invoice.py','class MarketplaceResponse'),('backend/tests/test_milestone3_policy.py','def test_T51_concurrent_acceptance')],
 'Financial amount/participant changes are deliberately not available as arbitrary funded edits. Future contract-changing amendments need a separately approved implementation.'),
('4','Atomic financial accounting','IMPLEMENTED AND LOCALLY VERIFIED',
 'Bounded exact decimal input becomes integer paise; INR is the only supported currency. An append-only double-entry journal records signed postings, currency, references and fingerprinted idempotency keys. Deferred PostgreSQL constraints reject unbalanced commits and protected-account overdrafts; clearing/loss accounts have separate rules.',
 'Funding, allocations and reservations share their business transaction. Consistent account/parent locks and bounded serialization/deadlock retries replace fragile balance updates. Corrections use compensating postings. Legacy values are retained in quarantine instead of becoming verified funds. Displayed balances use journal queries, and provider reservation returns are excluded from gross release totals.',
 [('backend/app/services/accounting.py','def post'),('backend/app/models/journal.py',None),('backend/tests/test_milestone4_accounting.py','def test_database_rejects_unbalanced_commit'),('backend/app/services/financial_view.py','def released_total')],
 'Any actual legacy balance must be reconciled against external evidence before an audited import or correction. No blanket backfill or production reconciliation has been performed.'),
('5','Recoverable checkout capture and webhook processing','IMPLEMENTED AND LOCALLY VERIFIED',
 'Payment attempts persist before network requests. Orders derive payer, amount, currency and invoice from server state. Checkout binds the stored order to constant-time HMAC verification and authenticated provider capture evidence. One provider payment cannot fund multiple obligations; invalid replays cannot downgrade a captured record.',
 'A durable signed raw-body webhook inbox acknowledges only accepted records. Scoped event IDs and journal business keys deduplicate different events describing one capture. Leases, retries, backoff and quarantine retain failed work. Provider requests run outside database transactions, and lost order responses are reconciled before creating anything again.',
 [('backend/app/services/payment_service.py','def create_payment_order'),('backend/app/services/payment_inbox.py','def accept_event'),('backend/tests/test_milestone5_payments.py','def test_callback_webhook_race_one_credit')],
 'Four controlled callback/webhook schedules pass. Real Razorpay TEST credentials and recorded external integration results are absent; test-owned transport evidence is not provider certification.'),
('6','Disputes cancellation and partial settlement','IMPLEMENTED LOCALLY WITH POLICY GATES',
 'Both dispute entry points create a visible case and freeze its allocation atomically. Both parties can submit evidence. Immutable decisions record adjudicator, reason, evidence, complete release/refund allocation and operation key. Appeals append history without reopening a paid obligation. Dispute opening and release serialize with one valid outcome.',
 'Draft/sent cancellation, funded-unassigned refunds, mutual active exits and adjudicated contested exits conserve funds. Submitted work cannot be confiscated unilaterally. A INR 40 refund from INR 100 leaves INR 60 for other milestones. Versioned submissions, limited revisions, abandonment notices, evidence windows and overdue-case escalation are represented.',
 [('backend/app/services/settlement_service.py','def allocate'),('backend/app/services/dispute_service.py','def raise_dispute'),('backend/tests/test_milestone6_settlements.py','def test_partial_refund'),('backend/tests/test_milestone10_operations.py','def test_dispute_release_serialization')],
 'Deadline values are explicit defaults, not externally approved legal terms. Staffed adjudication, appeal handling and binding contractual approval remain launch blockers.'),
('7','Durable deadlines and notifications','IMPLEMENTED AND LOCALLY VERIFIED',
 'Optional automatic approval requires versioned acceptance by both parties. Its 24-hour clock starts only when the client explicitly acknowledges the submission notification in the app; queued or provider-accepted email cannot start it. Persistent jobs claim atomically, lease, recover, retry and fence stale workers.',
 'Execution rechecks submission version, state, deadline, dispute freeze, accepted policy and funds inside settlement. Failure rolls approval back. A transactional outbox uses escaped SendGrid templates and visible retries. Signed delivery/bounce evidence is deduplicated and retained; delivery and in-app read remain distinct. A killed worker lease was reclaimed in a separate process test.',
 [('backend/app/services/durable_work.py','def execute'),('backend/app/services/email_events.py','def accept'),('backend/tests/test_milestone7_workers.py','def test_release_failure'),('backend/tests/test_milestone10_operations.py','def test_process_death')],
 'Actual SendGrid delivery, sender domain setup and production job scheduling/alert routing are UNVERIFIED. Unknown delivery never silently starts a contractual deadline.'),
('8','Provider settlement refunds and reconciliation','PARTIAL WITH LIVE OPERATIONS BLOCKED',
 'The Route adapter supports provider-held beneficiary references, verification/cooling-off checks, MFA, limits and risk holds. Persistent transfer/refund intents reserve project-specific entitlement and distinguish reserved, sending, pending, unknown, succeeded, failed and reversed outcomes. A timeout preserves the reservation; reconciliation retrieves the original operation before retry.',
 'Original-source partial refunds and compensating reversals have local transport tests. Provider completion is explicitly distinct from bank credit. Scheduled payment/intent reconciliation flags mismatches, fees/tax differences and unmatched events. Chargeback intake applies holds and requires an approved loss-account policy.',
 [('backend/app/services/provider_adapter.py','class RazorpayRoute'),('backend/app/services/provider_settlement.py','def reserve'),('backend/tests/test_milestone8_provider.py','def test_transfer_timeout')],
 'Partner operating model and actual KYC/Route field semantics are unapproved. Real TEST integration, bank-settlement reports, comprehensive fee/tax reconciliation, transfer-reversal orchestration certification and audited repair commands remain incomplete launch gates.'),
('9','Trustworthy user flows and account protection','IMPLEMENTED LOCALLY WITH EXTERNAL GATES',
 'Three focused commits cover transaction UX (f96c9e4), communication (02fc131) and account lifecycle (1a78237). Atomic invoice-with-milestones creation preserves input on failure. Checkout waits for server confirmation. Balances separate escrow, earned/refund entitlement, reservations and provider outcomes. Reviews are explicitly client-to-freelancer only; Account/Profile/Settings actions now lead to working account screens.',
 'Chat authenticates without URL tokens, validates message/link size/protocol, revalidates accounts/sessions, enforces shared quotas and uses PostgreSQL pub/sub. Two separate processes received the same committed message. MFA-protected export and closure preserve unsettled obligations; pseudonymization requires an approved elapsed retention period and audit trail. Versioned commercial terms store gross/net/fee values with unapproved tax rules clearly marked.',
 [('frontend/tests/browser/journey.mjs',None),('backend/app/services/account_lifecycle.py','def complete_closure'),('backend/tests/test_milestone10_multiprocess_chat.py','def test_two_processes'),('backend/tests/test_milestone9_transactions.py',None)],
 'The seven browser journeys use actual Chromium and production components with isolated test identity/provider boundaries. Real external SSO/hosted checkout, approved privacy retention, fiscal documents and credit notes remain unverified or incomplete.'),
('10','Deployment recovery and release evidence','LOCAL EVIDENCE COMPLETE STAGING NOT APPROVED',
 'Production configuration rejects debug, wildcard origin/host/proxy trust, missing shared limits, missing persisted money control and incompatible provider environments. Live enablement requires recorded partner/privacy/tax/contract approvals. Shared quotas fail closed on dependency outage; security headers, explicit OpenAPI visibility, readiness and graceful worker shutdown are implemented.',
 'The reference API/worker/PostgreSQL/nginx topology uses secret files, TLS termination and a restricted application database role. Audited incident controls stop new movement while read-only reconciliation remains possible. Metrics cover journal invariants, escrow drift, reconciliation, aged operations, failed/bounced notices, failed jobs, risk holds and worker health. AES-256-GCM backups authenticate before isolated restore and refuse nonempty targets.',
 [('backend/app/core/config.py','def production_contract'),('backend/app/services/operations.py','def set_money_control'),('scripts/encrypted_backup.py','def restore'),('backend/tests/test_milestone10_recovery.py','def test_encrypted_restore'),('infra/deploy/compose.yaml',None)],
 'Actual staging deployment, managed TLS/CSP/provider integration, offsite backup scheduling, production-volume recovery, on-call routing and independent security review remain UNVERIFIED. No controlled live launch is approved.')]

parts=['# PaySure consolidated implementation report','',f'Prepared for the repository owner by Codex on 8 October 2026. Implementation checkpoint {commit}, branch codex/security-financial-hardening. Original audited commit 49f5f285c004ae7d85659c089146eaf5ff135c12.','',
 '**Decision: NO real-money launch today.** The implementation closes the demonstrated identity, authorization, synthetic-money, migration and atomic-accounting defects and adds recoverable workflows. Milestones 1–10 now have code and local evidence, but milestone 8 and the deployed acceptance portion of milestone 10 are not complete. External approvals and several settlement/compliance capabilities remain explicit blockers.','',
 f'The final migrated PostgreSQL suite has {count} passing cases with no expected failures. Seven frontend unit tests, lint, production build and seven Chromium journey scenarios pass. A separate clean locked environment also passed the full regression suite. Local pip-audit and npm audit report zero known vulnerabilities. One Starlette/httpx deprecation warning remains; it does not require an undeclared compatibility install.','',
 '## Product promise and trust boundary','',
 'PaySure serves India-first freelance clients and freelancers who need milestone payment protection. The intended promise is that funding exists before work starts, only approved or fairly adjudicated milestones receive allocations, and neither party can bypass the other party’s rights. The journal is authoritative for internal money. A journal entitlement is not evidence that a bank has credited the recipient. The approved payment partner must control any real custody and settlement arrangement.','',
 'Clients own their funding decisions, choose eligible applicants and review delivery. Assigned freelancers submit and revise work. Admins need recent MFA and may adjudicate within the case policy; they cannot mint synthetic money or use ordinary profile updates to grant privileges. Workers act only through persisted, version-checked, locked commands. Identity provider configuration, external provider evidence, audited privileged operations and a reconciled immutable journal remain essential trust assumptions.','',
 '## Milestone results','',
 '| Step | Result |','|---|---|']
parts += [f'| {n} {title} | {status} |' for n,title,status,*_ in milestones]
for n,title,status,p1,p2,refs,limit in milestones:
 parts += ['',f'## Milestone {n} {title}','',status+'.','',p1,'',p2,'','Evidence: '+'; '.join(evidence(f,k) for f,k in refs)+'.','',limit]
parts += ['', '## Verification results and limits','',
 f'Backend: {count} passed against migrated PostgreSQL 18.4. Raw result: docs/evidence/milestone-10-backend-results.xml. The isolated clean install used Python 3.13.11 and the committed uv lock, installed 80 packages and required no hidden compatibility changes. See milestone-10-clean-install.txt and milestone-10-clean-tests.txt; the final hardening run also used that clean interpreter.', '',
 'Migration checks create an empty schema and upgrade a representative previous schema containing users, funded invoices, milestones and disputes. They compare column/enum/check/unique constraints to the ORM and verify preserved data. Financial tests never conceal missing migrations with create_all.','',
 'Concurrency and failure evidence covers four callback/webhook race schedules, concurrent application acceptance, concurrent protected-account spending, both dispute/release orderings, provider timeouts and response loss, duplicate/reordered events, killed uncommitted journal writes, killed claimed jobs, dependency outage and cross-process chat. A fixture load of 40 financial commands across eight threads completed with zero drift. This is a correctness exercise, not a production capacity benchmark.','',
 f'Recovery: encrypted dump {restore["backup"]["seconds"]} seconds; isolated restore {restore["restore"]["seconds"]} seconds; {restore["tables_preserved"]} tables compared and {restore["rows_preserved"]} seeded rows preserved. Fixture data loss: zero rows. Journal drift: zero paise. Immutable triggers remained effective, a worker lease was reclaimed, and tampering was rejected. Production RTO/RPO, offsite retention, key recovery and backup scheduling remain UNVERIFIED.','',
 'Browser: rejected creation retained inputs; valid creation and capture displayed INR 100; application acceptance assigned the freelancer; submission, client approval and release displayed INR 100 earned and zero escrow; profile/export/blocked closure worked; missing Route approval surfaced an actionable failure; admin reporting and refused premature closure worked. These runs found and fixed the CSS reset overriding sidebar spacing, completed status labelled Draft, expired ORM responses serializing as empty objects, and the frontend ignoring string-valued backend errors.','',
 'Dependency and build evidence: docs/evidence/milestone-10-python-audit.json, milestone-10-npm-audit.json, milestone-10-frontend-tests.txt, milestone-10-frontend-lint.txt and milestone-10-frontend-build.txt. No advisory exception was needed. Remote CI is UNVERIFIED; the checked-in workflow has not been executed by GitHub in this session.','',
 '## Changes in the original audit findings','',
 'All 35 findings are mapped below. Locally verified means the relevant implementation and successor tests pass; it is not an independent production-security certification. Original source references remain tied to the audited baseline. The companion evidence report maps all 78 original parameterized checks, including replaced contracts.','',
 '| Finding | Current result |','|---|---|']
parts += [f'| {f["id"]} {f["title"]} | {f["status"]}. {f["remaining"]} |' for f in data['original_findings']]
parts += ['', '## Release gates and remaining work','', (ROOT/'docs/release-checklist.md').read_text().split('## Remaining implementation')[0].split('**Decision:')[1].split('\n\n',1)[1], '', '## Top ten remaining priorities','', (ROOT/'docs/release-checklist.md').read_text().split('## Remaining implementation and operating work in priority order')[1].strip(), '', '## How to verify the implementation','',
 'Use the repository README, backend/.env.example and docs/milestone-10-operations.md. Install with uv sync --project backend --frozen --all-extras --group dev. Create an empty local paysure_test database, set TEST_DATABASE_URL, and point PG_BIN to PostgreSQL 18 pg_dump/pg_restore. Run uv run --project backend --frozen --all-extras --group dev pytest backend. Install the frontend using npm ci, then npm test, npm run lint and npm run build. The browser job in .github/workflows/ci.yml starts the isolated test API/Vite fixtures and replays frontend/tests/browser/journey.mjs.','',
 'Do not enable real money by copying browser-fixture settings. Production requires the managed integration secrets, written operating-model and legal/accounting approvals, no unexplained reconciliation differences, staging verification, and an audited persisted enablement. A pause cannot recall a provider request already sent; retain its reservation and reconcile it. Roll forward database changes and preserve financial history during recovery.','',
 '## Evidence package','',
 'The evidence and tests Word report contains the module inventory, all original check mappings, commands, measured recovery results and limitations. Machine-readable full test results and mapping are under docs/evidence. The complete audit Word report preserves the original Phase 1–5 audit and its exact baseline scope, followed by remediation context. The plain-text Word/TXT report provides the same decision and step results without technical table density.','',
 'Documentation checked for notification signature handling: Twilio SendGrid Event Webhook Security, https://www.twilio.com/docs/sendgrid/for-developers/tracking-events/getting-started-event-webhook-security-features. The implementation verifies ECDSA over timestamp plus raw body and uses immutable event IDs to deduplicate retries. No external approval is inferred from this documentation.']
full='\n'.join(parts)
(ROOT/'docs/implementation-report.md').write_text(full+'\n')

modules=Counter(t['class'] for t in data['backend_tests'])
evidence_md=['# PaySure evidence and tests report','',f'8 October 2026. Checkpoint {commit}. This report accompanies the implementation report. {count} migrated PostgreSQL cases passed, all seven frontend tests and seven browser scenarios passed, and dependency scans found no known vulnerabilities. External provider/staging approval remains UNVERIFIED.','', '## Test environment and reproduction','',
 'Python 3.13.11; PostgreSQL 18.4; Node 24.19.0; npm 12.2.0; uv 0.12.23. Dependencies come from backend/uv.lock and frontend/package-lock.json. An empty local test database is migrated by Alembic. Most tests isolate service commits in savepoints; race/recovery/migration tests use independently created local databases. Production credentials, user records and payment URLs were not used.','',
 'Final backend command: PG_BIN=<PostgreSQL 18 client directory> TEST_DATABASE_URL=<local paysure_test URL> <clean locked Python> -m pytest backend -q --tb=short --junitxml=<results.xml>. Frontend commands: npm ci; npm test; npm run lint; npm run build; npm audit --json. Python scan: pip-audit --local --format json. The recovery archive uses a test-owned encryption key generated inside the fixture.','',
 '## Backend result inventory','', '| Test module | Passing cases |','|---|---|']
evidence_md += [f'| {k.replace("tests.","")} | {v} |' for k,v in sorted(modules.items())]
evidence_md += ['', 'Every individual test name, parameterization and duration is retained in docs/evidence/milestone-10-backend-results.xml and release-mapping.json. There are no skipped/expected-failure cases in the final result. The one warning is the declared Starlette/httpx compatibility deprecation.','', '## Financial failure and recovery evidence','']
for f in ['docs/milestone-4-accounting.md','docs/milestone-5-payments.md','docs/milestone-6-settlements.md','docs/milestone-7-workers.md','docs/milestone-8-provider-settlement.md']:
 evidence_md.append('Supporting implementation contract: '+f+'.')
evidence_md += ['', f'Restored {restore["tables_preserved"]} tables and {restore["rows_preserved"]} seeded rows; zero missing rows and zero paise drift. Restore elapsed {restore["restore"]["seconds"]} seconds for this small local fixture. Checks covered authenticated decryption, journal immutability after restoration, reclaimed worker lease, nonempty-target refusal and tampered archive rejection. Production-volume/offsite RTO/RPO is UNVERIFIED. See docs/evidence/milestone-10-restore-drill.json.','',
 'Controlled schedules are encoded in test_milestone3_policy.py, test_milestone4_accounting.py, test_milestone5_payments.py and test_milestone10_operations.py. Separate process death occurs before journal commit and after durable job claim. Shared chat is exercised by two independent processes in test_milestone10_multiprocess_chat.py. These tests are local correctness evidence, not actual deployed-topology certification.','',
 '## Browser evidence','']
evidence_md += [f'- PASS {t["name"]}' for t in journey['results']]
evidence_md += ['',journey['scope']+'.','', 'Screenshots and results: docs/evidence/milestone-10-client-release-final.png, milestone-10-account-blocked.png, milestone-10-admin-final.png and milestone-10-journey-results.json. Browser fixtures are excluded from the packaged app runtime. Their request quota is raised because fetching a new test token adds requests that real Clerk token caching does not; the production quotas are separately exercised with low controlled limits.','', '## All original checks mapped','',
 'The original 72 parameterized T checks plus six C controls equal 78. This is a replacement-contract mapping, not a claim that obsolete exploit fixtures ran unchanged against removed authentication shortcuts. Each module path is relative to backend/tests. Replaced contracts include synthetic wallets, visitor-triggered approval, free-form external refunds and OpenAPI exposure.','']
for c in data['original_checks']:
 evidence_md += [f'### {c["id"]} '+c['original_check'].split(c['id']+'_',1)[-1].replace('_',' '),c['notes']+'.',f'Evidence: {c["evidence"]}; {c["passing_cases_in_evidence_module"]} passing parameterized cases in that module. Status: {c["status"]}.','']
evidence_md += ['## Findings and release gates','', 'All 35 findings are mapped in the consolidated implementation report and docs/release-evidence-mapping.md. Machine-readable rows are in docs/evidence/release-mapping.json. The release checklist identifies the owner role and evidence for every outstanding partner, tax, contract, privacy, reconciliation, staging, recovery and independent-review gate. No launch approval has been fabricated.']

plain=['# PaySure plain text implementation report','', 'Prepared on 8 October 2026.','', 'The project is safer than the original audited version, but it is not approved for real money. The code now blocks the demonstrated authentication and authorization shortcuts, uses atomic journal accounting and supports recoverable financial workflows. Real payment-partner integration, legal/accounting approvals and deployed operational evidence are still required.','', f'Results: {count} backend tests passed. Seven frontend tests passed. Lint and production build passed. Seven browser scenarios passed. Python and JavaScript scans found zero known vulnerabilities. The encrypted restore preserved all fixture rows with zero money drift.','']
for n,title,status,p1,p2,refs,limit in milestones:plain += [f'## Step {n} {title}',status+'.',p1,limit,'']
plain += ['## What happens next',(ROOT/'docs/release-checklist.md').read_text().split('## Remaining implementation and operating work in priority order')[1].strip(),'', 'The full implementation report explains the code, evidence and limits for each step. The evidence report maps every original check. Keep live money off until the release checklist is approved.']
plain_text='\n\n'.join(plain)
(OUT/'PaySure plain text report.txt').write_text(re.sub(r'^#+\s*','',plain_text,flags=re.M))

audit_intro=f'''# PaySure complete audit and remediation context

This document preserves the complete audit performed on 7 October 2026 against commit 49f5f285c004ae7d85659c089146eaf5ff135c12, including intent, README verification, setup/testing, 35 severity-ranked findings, priorities and verdict. It is followed by a current remediation context. Original source line numbers, claims of missing features and historical test failures refer to that baseline, not the hardened code.

Current checkpoint {commit} on 8 October 2026 has {count} passing migrated PostgreSQL cases and the implementation described in the separate consolidated report. Real-money launch is still NO because partner approval, settlement/compliance completion, staging and independent review remain outstanding. Read the current mapping before treating any historical finding as still exploitable or completely resolved.

'''
audit_md=audit_intro+(E/'original-audit-report.txt').read_text()+ '\n\n## Current remediation context\n\n'+ '\n'.join(f'{f["id"]}: {f["status"]}. {f["remaining"]}' for f in data['original_findings'])

def clean(s):
    s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'\1 (\2)',s)
    return s.replace('**','').replace('`','').replace('₹','INR ').replace('→',' to ').replace('—',' - ').replace('–','-').replace('✅','PASS').replace('❌','FAIL')

def inline(p,s):
    # Preserve bold and inline-code meaning without Markdown residue.
    for chunk in re.split(r'(\*\*.*?\*\*|`[^`]+`)',s):
        run=p.add_run(clean(chunk));run.bold=chunk.startswith('**')
        if chunk.startswith('`'):run.font.name='DejaVu Sans Mono';run.font.size=Pt(9)


def doc_base():
    d=Document()
    for border in d.styles.element.xpath('.//w:pBdr'):border.getparent().remove(border)
    section=d.sections[0]
    section.page_width=Inches(8.5);section.page_height=Inches(11)
    section.top_margin=section.bottom_margin=Inches(.72);section.left_margin=section.right_margin=Inches(.72)
    normal=d.styles['Normal'];normal.font.name='Calibri';normal.font.size=Pt(11);normal.paragraph_format.space_after=Pt(6);normal.paragraph_format.line_spacing=1.08
    for name,size in [('Title',25),('Heading 1',16),('Heading 2',13),('Heading 3',11)]:
        st=d.styles[name];st.font.name='Calibri';st.font.size=Pt(size);st.font.color.rgb=RGBColor(0,0,0);st.font.bold=True;st.paragraph_format.space_before=Pt(13);st.paragraph_format.space_after=Pt(6);st.paragraph_format.keep_with_next=True
    footer=section.footer.paragraphs[0];footer.alignment=2
    r=footer.add_run();r.font.size=Pt(9);r.font.color.rgb=RGBColor.from_string('666666');f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),'PAGE');r._r.addnext(f)
    d.core_properties.author='Codex';d.core_properties.subject='PaySure implementation and evidence';return d


def table(d,rows):
    width=len(rows[0]);t=d.add_table(rows=0, cols=width);t.style='Table Grid';t.autofit=False
    borders=OxmlElement('w:tblBorders')
    for edge in ('top','left','bottom','right','insideH','insideV'):
        border=OxmlElement('w:'+edge);border.set(qn('w:val'),'single');border.set(qn('w:sz'),'4');border.set(qn('w:color'),'D9D9D9');borders.append(border)
    t._tbl.tblPr.append(borders)
    sizes={2:[3.1,3.9],3:[1.8,1.3,3.9],4:[1.65,.95,2.15,2.25],5:[.7,1.1,1.6,1.8,1.8]}.get(width,[7/width]*width)
    if width==4 and rows[0][0]=='Priority':sizes=[.55,2.8,.7,2.95]
    elif width==4 and rows[0][0]=='Actor':sizes=[.75,2,2.6,1.65]
    elif width==4 and rows[0][1]=='Status':sizes=[1.55,1.2,2.15,2.1]
    for col,w in zip(t.columns,sizes):col.width=Inches(w)
    for i,row in enumerate(rows):
        new_row=t.add_row();new_row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'));cells=new_row.cells
        for cell,w,value in zip(cells,sizes,row):
            cell.vertical_alignment=1;cell.width=Inches(w);p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(3);p.paragraph_format.line_spacing=1.0
            inline(p,value)
            for run in p.runs:run.font.size=Pt(9.5);run.bold=i==0
            if i==0:
                tcPr=cell._tc.get_or_add_tcPr();shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'EEEEEE');tcPr.append(shade)
        if i==0:
            trPr=t.rows[0]._tr.get_or_add_trPr();repeat=OxmlElement('w:tblHeader');trPr.append(repeat)
    d.add_paragraph().paragraph_format.space_after=Pt(1)


def render_md(text,filename):
    d=doc_base();lines=text.splitlines();i=0;first=True;in_code=False
    while i<len(lines):
        raw_line=lines[i];line=raw_line.strip();i+=1
        if not line:continue
        if line.startswith('```'):in_code=not in_code;continue
        if in_code:
            p=d.add_paragraph();p.paragraph_format.space_after=Pt(1);p.paragraph_format.line_spacing=1.0
            run=p.add_run('\n'.join(textwrap.wrap(clean(raw_line),width=100,replace_whitespace=False,drop_whitespace=False)) or ' ');run.font.name='DejaVu Sans Mono';run.font.size=Pt(8.5);continue
        if line.startswith('|'):
            rows=[]
            while True:
                if not re.match(r'^\|[\s:|\-]+\|$',line):rows.append([v.strip() for v in re.split(r'(?<!\|)\|(?!\|)',line.strip('|'))])
                if i>=len(lines) or not lines[i].strip().startswith('|'):break
                raw_line=lines[i];line=raw_line.strip();i+=1
            maxcols=max(map(len,rows));rows=[row+['']*(maxcols-len(row)) for row in rows];table(d,rows);continue
        if line.startswith('#'):
            level=len(line)-len(line.lstrip('#'));title=clean(line.lstrip('#').strip());title=re.sub(r'[^\w\s]',' ',title);title=re.sub(r'\s+',' ',title).strip()
            if first:d.add_paragraph(title,'Title');first=False
            else:d.add_paragraph(title,'Heading '+str(min(level,3)))
            continue
        if re.match(r'^[-*_]{3,}$',line):continue
        if line.startswith('- '):p=d.add_paragraph(style='List Bullet');inline(p,line[2:]);continue
        p=d.add_paragraph();inline(p,line)
        if (line.isupper() and len(line)<120) or re.match(r'^\*\*F\d+',line):p.paragraph_format.keep_with_next=True
    path=OUT/filename;d.save(path);return path

paths=[render_md(full,'PaySure consolidated implementation report.docx'),render_md(audit_md,'PaySure complete audit report.docx'),render_md('\n'.join(evidence_md),'PaySure evidence and tests.docx'),render_md(plain_text,'PaySure plain text report.docx')]
print(json.dumps({'reports':[str(p) for p in paths],'backend_passed':count,'checkpoint':commit},indent=2))
