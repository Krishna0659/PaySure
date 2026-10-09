import hmac
import hashlib
import json
from dataclasses import dataclass
from fastapi import HTTPException
from app.core.config import settings
from app.core.money import require_money_enabled
from app.core.policy import atomic_command, transition
from app.models import Payment, PaymentStatus, Escrow, Invoice


def verify_razorpay_signature(raw_body, secret, signature):
    if not secret or not signature or not signature.isascii():
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@dataclass(frozen=True)
class VerifiedWebhook:
    """Retain signed bytes, not a mutable parsed dict or a system/admin boolean."""

    raw_body: bytes
    signature: str

    @property
    def payload(self):
        if not verify_razorpay_signature(
            self.raw_body, settings.RAZORPAY_WEBHOOK_SECRET, self.signature
        ):
            raise HTTPException(400, "Webhook signature verification failed")
        try:
            result = json.loads(self.raw_body)
            if not isinstance(result, dict):
                raise ValueError()
            return result
        except (ValueError, TypeError):
            raise HTTPException(400, "Invalid webhook body")

    @property
    def entity(self):
        payload = self.payload
        kind = "refund" if payload.get("event") == "refund.processed" else "payment"
        return payload.get("payload", {}).get(kind, {}).get("entity", {})


def provider_invoice(db, actor, invoice_id, event):
    if not isinstance(actor, VerifiedWebhook) or actor.payload.get("event") != event:
        raise HTTPException(403, "A verified provider event is required")
    invoice = (
        db.query(Invoice)
        .filter(Invoice.id == invoice_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    entity = actor.entity
    query = db.query(Payment).join(Escrow).filter(Escrow.invoice_id == invoice.id, Payment.provider_scope == settings.RAZORPAY_KEY_ID)
    if event == "refund.processed":
        query = query.filter(Payment.razorpay_payment_id == entity.get("payment_id"))
    else:
        query = query.filter(Payment.razorpay_order_id == entity.get("order_id"))
    if query.first() is None:
        raise HTTPException(403, "Provider event is not bound to this invoice")
    return invoice


def _event_payment(db, actor, event):
    if not isinstance(actor, VerifiedWebhook) or actor.payload.get("event") != event:
        raise HTTPException(403, "A verified provider event is required")
    entity = actor.entity
    if not isinstance(entity, dict):
        raise HTTPException(400, "Invalid provider entity")
    query = db.query(Payment).filter(Payment.provider_scope == settings.RAZORPAY_KEY_ID)
    if event == "refund.processed":
        key = entity.get("payment_id")
        query = query.filter(Payment.razorpay_payment_id == key)
    else:
        key = entity.get("order_id")
        query = query.filter(Payment.razorpay_order_id == key)
    if not isinstance(key, str) or not key:
        raise HTTPException(400, "Missing provider reference")
    payment = query.first()
    if payment is None:
        return None, None
    invoice = provider_invoice(db, actor, payment.escrow.invoice_id, event)
    db.refresh(payment)
    return payment, invoice


@atomic_command
def handle_payment_captured(db, actor):
    require_money_enabled("capture", db=db)
    payment, invoice = _event_payment(db, actor, "payment.captured")
    if payment is None:
        return {"status": "ignored", "reason": "order not found"}
    from app.services.payment_service import validate_capture

    validate_capture(payment, actor.entity)
    if payment.status == PaymentStatus.captured:
        if payment.razorpay_payment_id != actor.entity.get("id"):
            raise HTTPException(409, "Conflicting capture")
        return {"status": "already_processed"}
    if invoice.status != "sent":
        raise HTTPException(409, "Invoice cannot accept funding in its current state")
    transition(payment, "payment.capture", PaymentStatus.captured)
    payment.razorpay_payment_id = actor.entity["id"]
    db.flush()
    from app.services.escrow_service import fund_escrow

    fund_escrow(db, invoice.id, actor=actor, payment_id=payment.id)
    return {"status": "ok"}


@atomic_command
def handle_payment_failed(db, actor):
    payment, invoice = _event_payment(db, actor, "payment.failed")
    if payment is None:
        return {"status": "ignored", "reason": "order not found"}
    if payment.status in (PaymentStatus.failed, PaymentStatus.captured):
        return {"status": "already_processed"}
    transition(payment, "payment.fail", PaymentStatus.failed)
    return {"status": "ok"}


@atomic_command
def handle_refund_processed(db, actor):
    require_money_enabled("refund", db=db)
    payment, invoice = _event_payment(db, actor, "refund.processed")
    if payment is None:
        return {"status": "ignored", "reason": "payment not found"}
    from app.models import SettlementIntent
    from app.services.provider_settlement import apply_evidence
    reference = actor.entity.get('id')
    intent = db.query(SettlementIntent).filter_by(provider_scope=settings.RAZORPAY_KEY_ID, provider_reference=reference, kind='refund').first()
    if intent is None:
        notes=actor.entity.get('notes') or {}
        try:
            import uuid
            intent=db.get(SettlementIntent,uuid.UUID(notes.get('paysure_intent','')))
        except (ValueError,TypeError):
            intent=None
    if intent is None or intent.payment_id!=payment.id or intent.kind!='refund':
        raise HTTPException(409,'Unmatched refund requires reconciliation; event retained')
    apply_evidence(db,intent.id,actor.entity)
    return {'status':'ok'}
