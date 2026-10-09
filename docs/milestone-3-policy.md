# Milestone 3 implementation result

Implemented shared database-authoritative actor/participant/owner/admin policy in `backend/app/core/policy.py`, enforced in routes and business commands. Privileged actors require recent MFA. Invoice-first locks serialize assignment, submission, release and disputes. Named transition matrix replaces generic status edits. Funded economic terms/assignments are locked; bilateral amendments currently permit description/deadline changes only and reject stale proposals. Unknown historical creators remain unknown; no ownership is fabricated.

Marketplace responses explicitly allow only public summary, title, amount, currency and deadline. Private resources require participation or authorized admin. Only onboarded active freelancers can apply to funded unassigned projects. Accepting selects one applicant and rejects competing applications atomically.

GET database transactions are read-only; identity provisioning uses POST sync; wallet reads do not create records. Automatic approval is disabled pending milestone 7. Funded cancellation is disabled pending milestone 6. Release requires prior client approval and no dispute.

Verification: migrated PostgreSQL suite **241 passed, 1 expected failure**; 59 new policy tests include denied requests with unchanged snapshots, mass assignment, mutual amendment, injected acceptance rollback and concurrent acceptance across three schedules. Frontend lint/build pass. Raw output is in `docs/evidence/milestone-3-*`. Remaining expected failure is F09 excessive financial release, assigned to milestone 4. Actual Clerk/provider deployment integration remains UNVERIFIED.
