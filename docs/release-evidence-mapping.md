# Release evidence mapping

This maps all 35 original findings and all 78 original parameterized checks to current implementation evidence. Original exploit fixtures used removed test-token shortcuts and are not presented as an unchanged rerun. Successor contracts are explicitly identified. Read this with the full current JUnit results and launch blockers.

## Findings

| ID | Current result | Evidence | Remaining gate |
|---|---|---|---|
| F01 Unsigned authentication tokens accepted in production | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone1_security.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F02 Caller controls JWT trust root; arbitrary issuer can impersonate admin | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone1_security.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F03 Any user can become administrator through profile onboarding | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone1_security.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F04 Production users can mint money; missing payment SDK silently enables fake capture | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone1_security.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F05 Arbitrary milestone approval, amount inflation and release without client consent | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone3_policy.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F06 Valid Razorpay signature can fund another, more expensive invoice | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone5_payments.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F07 Missing locks/idempotency cause concurrent double processing and ledger drift | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone4_accounting.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F08 Financial operations commit partially, then conceal failure | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone4_accounting.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F09 Escrow conservation, amount validation and currency arithmetic are not enforced | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone4_accounting.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F10 Disputes do not reliably freeze money or create an actionable case | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone6_settlements.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F11 Admin review can reopen resolved disputes and pay twice; decision lost | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone6_settlements.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F12 Cancellation and termination defeat payment protection; partial refunds strand other work | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone6_settlements.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F13 Fresh migrations produce an unusable application schema | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_migrations.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F14 Webhook acknowledgement is not a recoverable accounting protocol | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone5_payments.py | Actual provider integration and unmatched refund/reversal resolution need staging evidence |
| F15 Cross-project sensitive records readable by unrelated users | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone3_policy.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F16 Auto-approval is visitor-triggered, nonrecoverable and not tied to an agreed deadline policy | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone7_workers.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F17 No real withdrawal/payout or provider refund execution | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone8_provider.py | Actual Route onboarding, transfer/refund/bank settlement certification is UNVERIFIED |
| F18 Regulated custody/escrow operating model is not established | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone1_security.py | Custody, permitted holding, settlement, refunds, chargebacks and reusable balance permission are not approved |
| F19 Fraud, chargeback and beneficiary-risk controls absent | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone8_provider.py | Risk holds/limits/loss controls exist; partner KYC mapping, fraud operations and loss policy are not approved |
| F20 No immutable money ledger or database conservation backstop | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone4_accounting.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F21 Dependency security and test-install baseline are not deployable as documented | PARTIAL LAUNCH BLOCKER | backend/tests/test_password_compatibility.py | Zero advisory findings locally; remote CI execution remains UNVERIFIED |
| F22 No recovery when payment webhooks are lost, delayed or inconsistent | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone8_provider.py | Payment/intent reconciliation exists; provider settlement reports, fees/taxes and audited repair procedures are not certified end to end |
| F23 Dashboard/admin totals do not describe the money actually moved | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone9_transactions.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F24 Email notification paths silently fail and interpolate unescaped user content | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone7_workers.py | Escaped outbox/retry and signed bounce/delivery evidence tested; actual email provider delivery UNVERIFIED |
| F25 Clients can apply as freelancers; assignment is not one atomic transition | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone3_policy.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F26 WebSocket lifecycle/abuse protections incomplete | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone9_chat.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F27 Default rate limit not wired globally; headers and deployment protections unverified | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone10_operations.py | Shared API limits/headers tested; actual TLS/proxy/CSP deployment is UNVERIFIED |
| F28 No complete cancellation, inactivity, revision or dispute-timeout policy | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone6_settlements.py | Exit/revision/evidence/escalation commands tested; binding policy and staffed adjudication SLA unapproved |
| F29 Fees, tax and legally useful invoicing absent | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone9_lifecycle.py | Versioned gross/fee/net terms implemented; GST/TDS applicability, fiscal documents and credit notes require approved rules and implementation |
| F30 Privacy/account closure and retention policy absent | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone9_lifecycle.py | Export/closure/pseudonymization implemented; approved retention and operational privacy process pending |
| F31 No operational detection or tested recovery for money failures | PARTIAL LAUNCH BLOCKER | backend/tests/test_milestone10_operations.py | Local encrypted restore and metrics tested; offsite schedule, staging recovery and alert routing UNVERIFIED |
| F32 Frontend can report success for incomplete invoice creation | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone9_chat.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F33 Locked-role update and README frontend configuration cause runtime failures | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_password_compatibility.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F34 Reviews and UI links overstate delivered functionality | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_milestone9_chat.py | No remaining instance demonstrated by the current local regression suite; independent review still required |
| F35 Documentation/package housekeeping masks the real integration baseline | IMPLEMENTED AND LOCALLY VERIFIED | backend/tests/test_password_compatibility.py | No remaining instance demonstrated by the current local regression suite; independent review still required |

## Original checks

| Original check | Current contract and evidence |
|---|---|
| test_T01_happy_path_conserves_wallets | Journal-derived capture and allocation conservation replaces synthetic-wallet happy path. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T02_unsigned_test_token_rejected_in_production | Unsigned token denied. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T03_first_login_cannot_choose_admin | Admin onboarding rejected. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T04_onboarding_cannot_be_reset_to_escalate | Onboarding cannot reset. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T05_locked_role_update_does_not_null_role | Locked roles clearly rejected without NULL. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T06_deposit_disabled_in_production | Public synthetic deposit absent. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T07_private_records_reject_outsiders[invoice] | Participant authorization on every nested resource. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T07_private_records_reject_outsiders[milestone] | Participant authorization on every nested resource. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T07_private_records_reject_outsiders[escrow] | Participant authorization on every nested resource. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T07_private_records_reject_outsiders[payments] | Participant authorization on every nested resource. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T07_private_records_reject_outsiders[dispute] | Participant authorization on every nested resource. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T08_outsider_cannot_create_milestone | Commands authorize milestone creation. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T09_outsider_cannot_approve_by_update_and_release | Privileged fields rejected; release requires client approval. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T10_assigned_freelancer_cannot_self_approve | Freelancer approval/release denied. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T11_outsider_cannot_release_approved[/milestones/{}/release] | Both release routes use shared client policy. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T11_outsider_cannot_release_approved[/escrow/release/{}] | Both release routes use shared client policy. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T12_milestone_totals_must_match_before_funding | Exact amount and allocation validation before funding. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T13_release_never_exceeds_escrow | Journal overdraft and conservation constraints. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T14_remaining_escrow_not_marked_complete | Terminal obligations require conserved residual. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T15_insufficient_funds_does_not_commit_funded | Failed funding transaction leaves no financial writes. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T16_wallet_failure_rolls_back_release | Injected post failure rolls back. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T17_dedicated_transition_guards[submit-client-403] | Named command transition guards. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T17_dedicated_transition_guards[approve-freelancer-403] | Named command transition guards. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T17_dedicated_transition_guards[approve-client-400] | Named command transition guards. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T17_dedicated_transition_guards[release-client-400] | Named command transition guards. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T18_repeated_release_rejected | Idempotency and terminal transition prevent repeat payment. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T19_cancel_active_project_rejected | Funded cancellation uses settlement rules. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T20_termination_cannot_confiscate_submitted_work | Mutual exit protects submitted work. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T21_invoice_status_not_mass_assignable | General update forbids status. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T22_negative_update_does_not_persist | Strict amounts and schemas before writes. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T23_dispute_creation_freezes_milestone | Dispute and freeze are atomic. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T24_outsider_cannot_raise_dispute | Outsider dispute denied. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T25_milestone_dispute_creates_admin_case | Both entry points create visible case. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T26_open_dispute_blocks_manual_release | Shared freeze blocks manual settlement. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T27_admin_resolution_once_happy_path[resolved_release] | Immutable resolution once after review and evidence window. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T27_admin_resolution_once_happy_path[resolved_refund] | Immutable resolution once after review and evidence window. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T28_review_cannot_reopen_resolved_case | Resolved cases cannot reopen for payment. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T29_partial_refund_leaves_other_funds_releasable | Partial refund leaves other allocations available. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_T30_autoapproval_due_and_repeat_once | Durable accepted-policy job replaces GET-triggered release. backend/tests/test_milestone7_workers.py (6 passing parameterized cases in module). |
| test_T31_autoapproval_before_deadline_no_release | Read acknowledgement plus 24h controls deadline. backend/tests/test_milestone7_workers.py (6 passing parameterized cases in module). |
| test_T32_autoapproval_respects_open_dispute | Execution rechecks dispute and current submission. backend/tests/test_milestone7_workers.py (6 passing parameterized cases in module). |
| test_T33_autoapproval_retries_failed_release | Failed release rolls back approval and retries. backend/tests/test_milestone7_workers.py (6 passing parameterized cases in module). |
| test_T34_valid_checkout_signature | Real HMAC verification with stored order and fetched capture. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T35_tampered_checkout_signature | Tampered signature denied. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T36_checkout_order_bound_to_record | Owner and stored order binding. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T37_checkout_signature_not_reusable_across_invoices | Provider evidence amount/currency/invoice binding. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T38_checkout_verification_checks_owner | Only payer verifies capture. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T39_invalid_replay_does_not_downgrade_captured | Invalid replay cannot downgrade captured record. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T40_mock_orders_fail_closed_in_production | No mock provider fallback. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T41_webhook_valid_tampered_raw_body | Raw body signature verified. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T42_webhook_sequential_duplicate_once | Durable inbox and business key deduplication. backend/tests/test_milestone5_payments.py (8 passing parameterized cases in module). |
| test_T43_webhook_retries_after_midflight_failure | Durable leased retry after failure. backend/tests/test_milestone5_payments.py (8 passing parameterized cases in module). |
| test_T44_webhook_amount_currency_checked | Captured provider evidence checked against contract. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T45_external_refund_updates_balances | Original-source matched refund intent and compensation. backend/tests/test_milestone8_provider.py (5 passing parameterized cases in module). |
| test_T46_chat_participant_checks | Chat participant policy. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T47_websocket_persists_message | Persisted messages and authenticated sockets. backend/tests/test_milestone9_chat.py (12 passing parameterized cases in module). |
| test_T48_inactive_user_cannot_connect_websocket | Disabled sockets rejected and revalidated. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T49_message_length_limited | Bounded validated payloads. backend/tests/test_milestone9_chat.py (12 passing parameterized cases in module). |
| test_T50_clients_cannot_apply_as_freelancers | Funded-only eligible freelancer applications. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T51_application_owner_guard_and_assignment | Atomic owner acceptance and concurrent one-winner assignment. backend/tests/test_milestone3_policy.py (59 passing parameterized cases in module). |
| test_T52_dashboard_reconciles_released_wallet | Journal read model replaces cached aggregate; provider reversal read-model regression in test_milestone8_provider.py. backend/tests/test_milestone9_transactions.py (4 passing parameterized cases in module). |
| test_T53_concurrent_release_exactly_once | Concurrent locked spending no double allocation. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T54_concurrent_wallet_locks_conserve_balance | Journal reservation spending replaces reusable wallet locks. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T55_arbitrary_issuer_cannot_impersonate_admin | Attacker issuer never controls fetch target. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T56_missing_expiration_rejected | Required expiration and claims verified. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T57_database_rejects_negative_wallet | Protected journal account nonnegativity replaces untrusted legacy wallet. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T58_paise_conversion_exact | Exact bounded paise conversion. backend/tests/test_milestone4_accounting.py (25 passing parameterized cases in module). |
| test_T59_missing_auth_and_non_admin_blocked | Missing auth/non-admin/MFA gates. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T60_concurrent_webhooks_apply_money_once | Four controlled callback-webhook schedules produce one credit. backend/tests/test_milestone5_payments.py (8 passing parameterized cases in module). |
| test_T61_checkout_identical_replay_idempotent | Identical verified capture retry returns original. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_T62_no_automatic_scheduler_registered | Persistent worker behavior replaces source-pattern absence check. backend/tests/test_milestone7_workers.py (6 passing parameterized cases in module). |
| test_T63_expired_and_wrong_algorithm_tokens_rejected | Expiry, algorithm and signature checks. backend/tests/test_milestone1_security.py (86 passing parameterized cases in module). |
| test_C01_cors_rejects_unlisted_origin | Exact CORS origin allowlist retained; original control passed; deployment origin contract tested. backend/tests/test_milestone10_operations.py (18 passing parameterized cases in module). |
| test_C02_deposit_rate_limit_enforced | Synthetic deposit endpoint removed; shared request limits replace deposit-only quota. backend/tests/test_milestone10_operations.py (18 passing parameterized cases in module). |
| test_C03_default_rate_limit_applies_to_undecorated_routes | Shared identity/IP quotas across app instances with fail-closed DB outage. backend/tests/test_milestone10_operations.py (18 passing parameterized cases in module). |
| test_C04_security_headers_present | API security headers tested; nginx TLS/CSP deployment remains UNVERIFIED. backend/tests/test_milestone10_operations.py (18 passing parameterized cases in module). |
| test_C05_freelancer_can_see_dispute_against_them | Both parties see/respond to cases in shared participant policy. backend/tests/test_milestone6_settlements.py (6 passing parameterized cases in module). |
| test_C06_openapi_remains_visible_with_debug_false | OpenAPI is deliberately default-off; explicit enablement tested. backend/tests/test_milestone10_operations.py (18 passing parameterized cases in module). |
