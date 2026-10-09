# Milestone 8 result and partner gates

Implemented a Razorpay Route transport adapter, separate from test-owned doubles. Transfers require explicit Route approval and a partner reference in addition to the default-off money gate. Beneficiary references must be provider-activated and bound to the application user, with recent MFA, audit history and a cooling-off hold. No KYC documents or bank numbers are stored locally. Exact partner account activation/KYC field mapping still requires sandbox certification; no live readiness is claimed.

Settlement intents reserve verified per-project entitlements before dispatch. Transfer/refund kind, source payment, beneficiary, paise amount and idempotency fingerprint persist. Timeouts stay unknown with reservations intact. Retrieval/reconciliation resolves unknown transfers before another creation can occur. Refund requests use Razorpay's documented X-Refund-Idempotency header and original source payment. Confirmed failures return reservations; full/partial reversals create compensating postings. Processed means provider-processed, bank credit remains unverified.

Scheduled reconciliation inspects attempts, payments, refunds and transfers; mismatches and nonzero provider fee/tax amounts without approved accounting treatment remain open issues. Risk holds, per-operation/daily limits and signed chargeback intake prevent silently debiting a freelancer wallet below zero. Realized chargeback loss posting needs explicit policy approval; otherwise the issue and holds stay visible.

Verification: **292 backend tests pass**, including timeout/response-loss reconciliation, duplicate reservation/dispatch, confirmed failure, partial/full reversal, original-source partial refund, beneficiary cooling-off/risk/limit checks and mismatched evidence retaining funds. Transport tests use doubles only. Actual partner sandbox capture/transfer/settlement, payout beneficiary certification, settlement/fee reports and approved reserve/holding/refund/chargeback rules are **UNVERIFIED launch blockers**. Unmatched external refunds are durably retained for reconciliation. Reversals requiring partner-specific multi-account allocation need certified integration before live use.

Primary provider references checked:
- https://github.com/razorpay/markdown-docs/blob/master/api/refunds/normal-refunds-idempotent.md
- https://razorpay.com/route/
- Installed Razorpay 2.0.1 payment/refund/transfer resource methods.
