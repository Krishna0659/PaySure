from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from sqlalchemy import text
from app.core.policy import atomic_command, require_admin
from app.models import MoneyControl, WorkerHeartbeat, SecurityEvent
from app.core.config import settings


def check_money_control(db):
    # Shared lock stays until the financial transaction ends. Disabling waits for
    # admitted commands; once committed, later commands see the disabled gate.
    row = (
        db.query(MoneyControl)
        .filter_by(key="money")
        .with_for_update(read=True)
        .populate_existing()
        .first()
    )
    if (row and not row.enabled) or (row is None and settings.OPERATIONS_GATE_REQUIRED):
        raise HTTPException(503, "Money movement paused by incident control")


@atomic_command
def set_money_control(db, enabled, reason, *, actor):
    admin = require_admin(db, actor)
    if not reason or not 10 <= len(reason) <= 2000:
        raise HTTPException(400, "Incident/ticket reason required")
    if enabled:
        settings.production_contract()
        from app.core.money import require_money_configuration

        require_money_configuration("incident resume")
        alarms = metrics(db)
        if (
            alarms["reconciliation_open"]
            or alarms["unbalanced_operations"]
            or alarms["negative_protected_accounts"]
            or alarms["escrow_state_drift"]
        ):
            raise HTTPException(
                409, "Resolve accounting/reconciliation alarms before resuming"
            )
    # Serialize first creation, then lock the same gate that commands share.
    db.execute(text("SELECT pg_advisory_xact_lock(731994001)"))
    row = db.query(MoneyControl).filter_by(key="money").with_for_update().first()
    if row is None:
        row = MoneyControl(key="money")
        db.add(row)
    row.enabled = enabled
    row.reason = reason
    row.updated_at = datetime.now(timezone.utc)
    db.add(
        SecurityEvent(
            action="money.resumed" if enabled else "money.paused",
            actor=str(admin.id),
            target_id="global",
            reason=reason,
        )
    )
    return row


def metrics(db):
    statements = {
        "unbalanced_operations": "SELECT count(*) FROM (SELECT o.id FROM journal_operations o LEFT JOIN journal_postings p ON p.operation_id=o.id GROUP BY o.id HAVING coalesce(sum(p.amount_paise),0)<>0 OR count(p.id)<2) s",
        "negative_protected_accounts": "SELECT count(*) FROM (SELECT a.key FROM journal_accounts a JOIN journal_postings p ON p.account_key=a.key WHERE a.kind NOT IN ('clearing','loss') GROUP BY a.key HAVING sum(p.amount_paise)<0) s",
        "escrow_state_drift": "SELECT count(*) FROM escrow e WHERE EXISTS(SELECT 1 FROM journal_accounts a WHERE a.key='escrow:'||e.invoice_id::text) AND e.total_amount*100 <> e.released_amount*100 + e.refunded_amount*100 + coalesce((SELECT sum(p.amount_paise) FROM journal_postings p WHERE p.account_key='escrow:'||e.invoice_id::text),0)",
        "reconciliation_open": "SELECT count(*) FROM reconciliation_issues WHERE status='open'",
        "aged_settlements": "SELECT count(*) FROM settlement_intents WHERE status IN ('reserved','sending','pending','unknown') AND created_at<now()-interval '30 minutes'",
        "aged_payments": "SELECT count(*) FROM payments WHERE attempt_state IN ('creating','unknown','ready') AND created_at<now()-interval '30 minutes'",
        "notification_failures": "SELECT count(*) FROM notification_outbox WHERE status IN ('failed','bounced')",
        "job_failures": "SELECT count(*) FROM durable_jobs WHERE status='failed'",
        "inbox_quarantine": "SELECT count(*) FROM payment_inbox WHERE status='quarantined'",
        "recent_privilege_events": "SELECT count(*) FROM security_events WHERE action LIKE 'admin.%' AND created_at>now()-interval '24 hours'",
        "active_risk_holds": "SELECT count(*) FROM risk_holds",
        "oldest_inbox_seconds": "SELECT greatest(0,extract(epoch from now()-min(created_at)))::bigint FROM payment_inbox WHERE status IN ('pending','processing')",
        "oldest_outbox_seconds": "SELECT greatest(0,extract(epoch from now()-min(created_at)))::bigint FROM notification_outbox WHERE status IN ('queued','processing')",
        "healthy_workers": "SELECT count(*) FROM worker_heartbeats WHERE seen_at>now()-interval '90 seconds' AND status='running'",
    }
    result = {
        name: int(db.execute(text(query)).scalar_one())
        for name, query in statements.items()
    }

    pool = db.get_bind().engine.pool
    if hasattr(pool, "checkedout"):
        result["pool_checked_out"] = pool.checkedout()
        result["pool_size"] = pool.size()
    return result


def heartbeat(db, key, status="running"):
    from sqlalchemy.dialects.postgresql import insert

    row = {"key": key, "seen_at": datetime.now(timezone.utc), "status": status}
    db.execute(
        insert(WorkerHeartbeat)
        .values(**row)
        .on_conflict_do_update(index_elements=["key"], set_=row)
    )
    from app.models import RateBucket
    import time

    db.query(RateBucket).filter(RateBucket.expires_at < int(time.time())).delete(
        synchronize_session=False
    )
    db.commit()
