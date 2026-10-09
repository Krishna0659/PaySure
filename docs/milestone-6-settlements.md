# Milestone 6 result

Both dispute entry points create a case and allocation freeze while holding the invoice lock. Evidence has a persisted window and decision deadline; both participants can submit evidence/read history. Release on another allocation remains possible. Decisions are separate immutable records with adjudicator, evidence references, reason, integer award/refund amounts and unique journal operation. Database triggers prevent editing completed cases, decisions and work history. Appeals create linked events with no repeat financial effect.

Draft/sent cancellation remains available before payment attempts. Funded unassigned cancellation refunds actual verified residuals, including reconciled legacy projects without milestones. Assigned/submitted/approved/partially settled work requires a fingerprinted mutual exit or case adjudication. Disputed allocations cannot be bypassed by an exit proposal. Legacy unverified balances remain blocked pending reconciliation. Partial refunds leave unrelated obligations active; mixed final settlements have an explicit settled state. Refund entitlement is not bank settlement.

Versioned submission/revision events preserve original content, revision limits reject indefinite cycles, and abandonment notices set explicit response windows without automatic confiscation. Deadline escalation is wired by milestone 7.

Verification: previous 275-test regression passed after implementation; **6 new settlement scenarios pass**, including evidence-window enforcement, 40/100 partial refund, split award, immutable history, nonpaying appeal, mutual exit, stale proposal, revision limit and both zero-/nonzero-milestone cancellation fixtures. See raw evidence. Production dispute staffing/SLA and contractual approval remain launch blockers.
