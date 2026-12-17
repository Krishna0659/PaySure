"""Durable verified acceptance, leased retries, separate business deduplication."""
import hashlib
import uuid
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from sqlalchemy import or_, and_
from sqlalchemy.dialects.postgresql import insert
from app.models import PaymentInbox
from app.core.config import settings
from app.core.policy import atomic_command
from app.services.webhook_service import VerifiedWebhook

@atomic_command
def accept_event(db, raw, signature, event_id):
    if len(raw) > 262144:
        raise HTTPException(413, 'Webhook too large')
    verified = VerifiedWebhook(raw, signature)
    payload = verified.payload
    if not isinstance(event_id, str) or not event_id or len(event_id) > 255:
        raise HTTPException(400, 'Provider event ID is required')
    digest = hashlib.sha256(raw).hexdigest()
    scope = settings.RAZORPAY_KEY_ID
    if not scope:
        raise HTTPException(503, 'Provider account scope is not configured')
    db.execute(insert(PaymentInbox).values(id=uuid.uuid4(),scope=scope,event_id=event_id,body_hash=digest,raw_body=raw,signature=signature).on_conflict_do_nothing(index_elements=['scope','event_id']))
    item = db.query(PaymentInbox).filter_by(scope=scope,event_id=event_id).one()
    if item.body_hash != digest:
        raise HTTPException(409, 'Provider event ID reused with conflicting body')
    return {'status': 'accepted', 'event_id': str(item.id)}

@atomic_command
def claim_event(db):
    now=datetime.now(timezone.utc)
    item=db.query(PaymentInbox).filter(PaymentInbox.scope==settings.RAZORPAY_KEY_ID, PaymentInbox.available_at<=now,or_(PaymentInbox.status=='pending',and_(PaymentInbox.status=='processing',PaymentInbox.lease_until<now))).order_by(PaymentInbox.created_at, PaymentInbox.id).with_for_update(skip_locked=True).first()
    if not item:
        return None
    item.status='processing'
    item.attempts+=1
    item.lease_until=now+timedelta(seconds=60)
    return item.id, item.attempts

@atomic_command
def process_event(db, item_id, attempt):
    from app.services.webhook_service import handle_payment_captured, handle_payment_failed, handle_refund_processed
    item=db.query(PaymentInbox).filter_by(id=item_id).with_for_update().one()
    if item.status!='processing' or item.attempts!=attempt:
        return
    actor=VerifiedWebhook(item.raw_body,item.signature)
    handlers={'payment.captured':handle_payment_captured,'payment.failed':handle_payment_failed,'refund.processed':handle_refund_processed}
    from app.services.provider_settlement import chargeback
    handlers.update({'payment.dispute.created':chargeback,'payment.dispute.lost':chargeback})
    handler=handlers.get(actor.payload.get('event'))
    if handler:
        result=handler(db,actor)
        if result.get('reason') in ('order not found','payment not found'):
            raise HTTPException(409,'Referenced operation not yet available')
    item.status='done' if handler else 'ignored'
    item.lease_until=None
    item.last_error=None

@atomic_command
def failed_event(db, item_id, attempt, error):
    item=db.query(PaymentInbox).filter_by(id=item_id).with_for_update().one()
    if item.status!='processing' or item.attempts!=attempt:
        return
    item.status='quarantined' if attempt>=8 else 'pending'
    item.available_at=datetime.now(timezone.utc)+timedelta(seconds=min(3600,2**attempt))
    item.lease_until=None
    # Never store raw provider messages, payloads, credentials or PII in errors.
    item.last_error=type(error).__name__


def run_once(db):
    claimed=claim_event(db)
    if not claimed:
        return False
    try:
        process_event(db,*claimed)
    except Exception as error:
        failed_event(db,*claimed,error)
    return True
