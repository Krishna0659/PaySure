# Engineering decisions and review gaps

- Retain PostgreSQL and the existing transaction model. More lanes can raise tail latency and compete for account locks. The queue experiment alone cannot select a deployment size.
- Keep settlement discovery separate from its invoice-first transition. A lock on the intent ahead of invoice locking would introduce another lock order. The bounded candidate window trades possible starvation for a predictable scan. Investigate blocked reservations rather than discarding them.
- A direct session lock avoids keeping an application transaction open across provider calls. The time gate records starts, so a crash can defer the next sweep by five minutes. Paged scans reduce memory, but per-payment journal and refund queries and remote reads remain. Query counts, resource budgets and deployed plans require measurement.
- Retain existing default-off controls. The existing local browser fixture simulates provider transport with test-owned credentials. Never expose its test identity or snapshot routes outside loopback.

## Security review scope

Source inspection found pinned RS256 verification and configured issuer checks, conditional audience checks, database actor reloads, recent MFA on privileged operations, signed raw-body verification, account-scoped inbox IDs and transaction-bound quotas. Verify deployed issuer, parties, audience, proxy trust and disabled-account handling independently. Test cross-owner access, replay with changed payload and expired keys on a migrated environment.

HTTP completion records use generated request IDs, route templates, status and microseconds. Count financial_command_failed events by fixed command and category. No body, user, raw URL or payment reference is required. The application logger adds a text prefix. Configure parsing accordingly and review all other sinks for sensitive fields. Request IDs do not yet propagate across durable queues.

The Python and JavaScript advisory scans passed on f3a9b24. No independent assessment, partner test confirmation or legal approval. Preserve all restrictions in release-checklist.md including legacy quarantine, accounting/tax, privacy, dispute staffing and payment-model approval.
