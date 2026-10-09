# Payment partner operating model decision

Status: **UNAPPROVED — LAUNCH BLOCKED**. Milestone 1 closes identity and synthetic-money entry points; it does not approve custody or establish a regulated escrow service. A Razorpay checkout integration alone is not evidence that the intended escrow or wallet product is permitted.

No partner agreement, product approval or legal sign-off has been supplied or verified. Each item below needs a written decision by the payment partner and the responsible business/legal owners, with an approval reference and implementation evidence. No choice is approved by this document.

| Decision | Required evidence and unresolved choice | Status |
| --- | --- | --- |
| Custody | Identify the legal custodian, account owner, safeguarding arrangements and which approved partner product holds funds. Decide whether PaySure ever controls customer money. | LAUNCH BLOCKER |
| Funding | Decide whether funds attach to one invoice through a provider capture, or another approved mechanism. Specify authorization versus capture timing and the funding source of record. | LAUNCH BLOCKER |
| Settlement | Identify seller/beneficiary onboarding, linked accounts, the settlement recipient, timing, reconciliation and which event makes a milestone payment irrevocable. Internal wallet credits are not settlement. | LAUNCH BLOCKER |
| Holding periods | Obtain permitted minimum/maximum holding periods, how milestone duration interacts with them, and expiry/unclaimed-funds disposition. No duration is assumed permitted. | LAUNCH BLOCKER |
| Refunds | Define original-source refund authority, partial refunds, fees, settlement reversals, failure/retry ownership and timelines. Internal balance increments do not prove a provider refund. | LAUNCH BLOCKER |
| Chargebacks | Allocate post-release chargeback liability, reserves, evidence duties, negative balances and recovery authority. | LAUNCH BLOCKER |
| Reusable balances | Explicitly decide whether reusable wallet balances are permitted by the approved product and applicable regulatory treatment. Until approved and implemented, no customer wallet top up is offered. | LAUNCH BLOCKER |
| Payouts | Specify bank/UPI payout rails, KYC and beneficiary verification, limits, failure/reversal handling and completion evidence. There is currently no payout implementation. | LAUNCH BLOCKER |

## Enforcement

`LIVE_MONEY_ENABLED=false` is the default in every environment. Captures, wallet funding, releases, refunds and dispute settlements stop before mutation when it is false. Auto-approval does not change state while money operations are disabled. HTTP/webhook processing uses 503 for blocked money operations so provider deliveries are not acknowledged as processed. Reconcile/replay legitimate queued provider events under an approved runbook before resuming; no recovery scheduler is implemented in this milestone.

Missing Razorpay configuration or SDK also blocks internal money operations. Enabling additionally requires `PAYMENT_OPERATING_MODEL_APPROVED=true` and a nonblank `PAYMENT_OPERATING_MODEL_APPROVAL_REF` pointing to the reviewed decision record. These are trusted deployment controls, not an approval process or proof of legal compliance. No setting has been enabled in the repository. Restrict deployment configuration access and record changes in the deployment audit trail.

All existing money services call `require_money_enabled` before changing money state. There is no payout route; any future provider payout integration must call the same gate before contacting the provider and needs separate settlement/idempotency tests. Never expose an HTTP endpoint that toggles these settings.

## Remaining release blockers

The earlier audit found separate ledger atomicity, balance consistency, concurrent releases, dispute freezes and schema/migration defects. They remain launch blockers beyond this milestone. Do not enable production money on the strength of milestone 1 tests. Previously created synthetic balances and mock orders must be identified and reconciled or quarantined before migration to real money; this change does not silently delete or legitimize them.
