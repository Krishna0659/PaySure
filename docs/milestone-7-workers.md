# Milestone 7 result

Persistent versioned policy records both participants' acceptance. No agreement without acceptance gets an automatic-release job. Submission history identifies the exact version; notifications and jobs are created in the same command transaction. The chosen deadline prerequisite is **authenticated recipient acknowledgement in the app**. Email queued/accepted is not proof of receipt. The 24-hour UTC deadline starts only after explicit acknowledgement. Unread notices hold automation and schedule escalation.

The standalone `python -m app.commands.worker` process claims work with SKIP LOCKED, durable leases, attempt fencing, bounded backoff and failure visibility. Execution rechecks latest submission, active participants, policy, deadline, dispute freeze and funds under the invoice lock. Approval/release commit together; failure leaves a recoverable submitted milestone. Case deadlines create overdue audit events without unfreezing contested funds.

The transactional outbox covers funding, submission, case opening/decision, release, split settlement and chat. SendGrid delivery fails visibly when configuration is missing; there is no silent no-op success. User content is escaped. Provider acceptance and explicit app read are separate states; provider delivery and bank credit are never inferred. Email delivery is at least once; a crash after provider acceptance can duplicate a notification but cannot duplicate settlement.

Verification: **287 backend tests passed**, including new held-deadline, stale-submission, dispute, retry rollback, lease-fencing and escaped-template/provider-error behavioral tests. Real email delivery and provider delivery/bounce callbacks remain UNVERIFIED until configured integration evidence exists.
