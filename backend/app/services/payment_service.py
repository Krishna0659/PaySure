import uuid
import hmac
import hashlib
from decimal import Decimal
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import Payment, PaymentType, PaymentStatus, Escrow, Invoice
from app.core.config import settings
from app.core.money import require_money_enabled
from app.core.policy import (
    actor_user,
    invoice_for,
    escrow_for,
    atomic_command,
    transition,
)
from app.services.escrow_service import _ensure_escrow, fund_escrow


def get_razorpay_client(*, read_only=False):
    if not read_only:
        require_money_enabled("payment provider")
    elif not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise HTTPException(503,"Provider read credentials unavailable")
    try:
        import razorpay

        return razorpay.Client(
            auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
        )
    except Exception as exc:
        raise HTTPException(
            503, "Razorpay client unavailable; payments disabled"
        ) from exc


def _order_view(payment):
    return {"razorpay_order_id": payment.razorpay_order_id, "amount": payment.amount,
            "currency": payment.currency, "payment_id": payment.id, "amount_paise": int(payment.amount * 100), "razorpay_key_id": settings.RAZORPAY_KEY_ID}


@atomic_command
def _prepare_order(db, data, actor):
    require_money_enabled("funding", db=db)
    invoice = invoice_for(db, data.invoice_id, actor, "client", lock=True)
    if invoice.status != "sent":
        raise HTTPException(409, "Only sent invoices may start funding")
    if data.currency != invoice.currency or data.amount != invoice.total_amount:
        raise HTTPException(400, "Payment terms do not match invoice")
    from app.core.amounts import paise
    from app.models import Milestone
    milestones = db.query(Milestone).filter_by(invoice_id=invoice.id).all()
    if not milestones or any(m.status != "pending" for m in milestones) or sum(paise(m.amount) for m in milestones) != paise(invoice.total_amount):
        raise HTTPException(409, "Funding requires a complete matching milestone allocation")
    escrow = _ensure_escrow(db, invoice)
    if escrow.status != "created":
        raise HTTPException(409, "Escrow is already funded or closed")
    existing = db.query(Payment).filter_by(escrow_id=escrow.id, payment_type=PaymentType.deposit).first()
    if existing:
        if existing.razorpay_order_id and existing.provider_scope == settings.RAZORPAY_KEY_ID:
            return {"existing": _order_view(existing)}
        raise HTTPException(409, "Existing payment attempt requires reconciliation; do not recharge")
    payment = Payment(escrow_id=escrow.id, amount=invoice.total_amount, currency=invoice.currency,
        payment_type=PaymentType.deposit, status=PaymentStatus.pending,
        payer_id=invoice.client_id, provider_scope=settings.RAZORPAY_KEY_ID, attempt_state="creating")
    db.add(payment)
    db.flush()
    return {"payment_id": payment.id, "invoice_id": invoice.id,
            "payload": {"amount": paise(invoice.total_amount), "currency": "INR", "receipt": payment.id.hex,
                        "notes": {"invoice_id": str(invoice.id), "payer_id": str(invoice.client_id)}}}


@atomic_command
def _store_order(db, payment_id, invoice_id, actor, order=None):
    invoice_for(db, invoice_id, actor, "client", lock=True)
    payment = db.get(Payment, payment_id, populate_existing=True)
    if order is None:
        payment.attempt_state = "unknown"
        return None
    from app.core.amounts import paise
    if not isinstance(order.get('id'), str) or not order['id'].startswith('order_') or order.get('amount') != paise(payment.amount) or order.get('currency') != payment.currency or order.get('receipt') != payment.id.hex:
        payment.attempt_state = "unknown"
        return None
    if payment.razorpay_order_id not in (None, order['id']):
        raise HTTPException(409, "Conflicting provider order")
    payment.razorpay_order_id = order['id']
    payment.attempt_state = "ready"
    return _order_view(payment)


def create_payment_order(db, data, *, actor=None):
    provider = get_razorpay_client()
    prepared = _prepare_order(db, data, actor)
    if 'existing' in prepared:
        return prepared['existing']
    # The durable attempt is committed before the external request. No DB locks
    # or Session transaction remain open across the provider network call.
    try:
        order = provider.order.create(prepared['payload'])
    except Exception as exc:
        _store_order(db, prepared['payment_id'], prepared['invoice_id'], actor)
        raise HTTPException(503, "Order outcome unknown; reconciliation required") from exc
    result = _store_order(db, prepared['payment_id'], prepared['invoice_id'], actor, order)
    if result is None:
        raise HTTPException(503, "Unverified order response; reconciliation required")
    return result


def reconcile_order(db, payment_id, *, actor=None):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    invoice_id = payment.escrow.invoice_id
    invoice_for(db, invoice_id, actor, "client")
    receipt = payment.id.hex
    db.rollback()
    # Receipt is unique. Zero/multiple matches NEVER authorize another create.
    response = get_razorpay_client().order.all({'receipt': receipt, 'count': 100})
    orders = [o for o in response.get('items', []) if o.get('receipt') == receipt]
    if len(orders) != 1:
        raise HTTPException(409, "Ambiguous order outcome remains held for investigation")
    return _store_order(db, payment_id, invoice_id, actor, orders[0])


def _verified_binding(db, data, actor, *, lock=False):
    invoice_id = db.query(Escrow.invoice_id).join(Payment).filter(Payment.id == data.payment_id).scalar()
    if invoice_id is None:
        raise HTTPException(404, "Payment record not found")
    invoice = invoice_for(db, invoice_id, actor, "client", lock=lock)
    payment = db.query(Payment).filter_by(id=data.payment_id).populate_existing().one()
    if payment.payer_id not in (None, invoice.client_id) or payment.provider_scope not in ('legacy', settings.RAZORPAY_KEY_ID):
        raise HTTPException(403, "Payment payer or provider scope mismatch")
    if payment.razorpay_order_id != data.razorpay_order_id or not payment.razorpay_order_id or payment.razorpay_order_id.startswith('order_mock_') or (payment.notes and 'Mock order' in payment.notes):
        raise HTTPException(400, "Payment order mismatch or unsupported legacy mock order")
    expected = hmac.new(settings.RAZORPAY_KEY_SECRET.encode(), f"{payment.razorpay_order_id}|{data.razorpay_payment_id}".encode(), hashlib.sha256).hexdigest()
    if not data.razorpay_signature.isascii() or not hmac.compare_digest(expected, data.razorpay_signature):
        raise HTTPException(400, "Payment signature verification failed")
    return payment, invoice


def verify_payment(db, data, *, actor=None):
    require_money_enabled("capture", db=db)
    _verified_binding(db, data, actor)
    db.rollback()  # release the authorization read transaction before network IO
    try:
        captured = get_razorpay_client().payment.fetch(data.razorpay_payment_id)
    except Exception as exc:
        raise HTTPException(503, "Unable to confirm provider capture") from exc
    return _apply_capture(db, data, captured, actor)


@atomic_command
def _apply_capture(db, data, captured, actor):
    require_money_enabled("capture", db=db)
    payment, invoice = _verified_binding(db, data, actor, lock=True)
    if captured.get('id') != data.razorpay_payment_id:
        raise HTTPException(400, "Provider payment ID mismatch")
    validate_capture(payment, captured)
    if payment.status == PaymentStatus.captured:
        if payment.razorpay_payment_id != data.razorpay_payment_id:
            raise HTTPException(409, "Conflicting provider payment")
        return payment
    if invoice.status != 'sent':
        raise HTTPException(409, "Invoice cannot accept a new capture")
    transition(payment, 'payment.capture', PaymentStatus.captured)
    payment.razorpay_payment_id = data.razorpay_payment_id
    payment.attempt_state = 'captured'
    db.flush()
    fund_escrow(db, invoice.id, actor=actor, payment_id=payment.id)
    return payment


def validate_capture(payment: Payment, entity: dict) -> None:
    if (
        not entity.get("id")
        or entity.get("order_id") != payment.razorpay_order_id
        or entity.get("status") != "captured"
        or entity.get("captured") is not True
        or type(entity.get("amount")) is not int
        or entity["amount"] != int(Decimal(str(payment.amount)) * 100)
        or entity.get("currency") != payment.currency
        or payment.razorpay_order_id.startswith("order_mock_")
        or (payment.notes and "Mock order" in payment.notes)
    ):
        raise HTTPException(400, "Provider capture does not match the stored payment")


def get_payments_for_escrow(db, escrow_id, *, actor=None):
    escrow_for(db, escrow_id, actor)
    return db.query(Payment).filter(Payment.escrow_id == escrow_id).all()


def get_wallet_summary(db: Session, user_id: uuid.UUID, *, actor=None) -> dict:
    from app.services.financial_view import user_view
    from app.models import Invoice, Escrow, JournalOperation, JournalPosting
    from app.core.amounts import rupees
    from sqlalchemy import func
    user = actor_user(db, actor)
    if user.id != user_id:
        raise HTTPException(403, "Not authorized for this summary")
    view = user_view(db, actor=actor)
    ids = [item['invoice_id'] for item in view['projects']]
    from app.services.financial_view import released_total
    released = released_total(db, ids)
    transactions = db.query(Payment).join(Escrow, Escrow.id == Payment.escrow_id).filter(Escrow.invoice_id.in_(ids)).order_by(Payment.created_at.desc()).all()
    return {'role': user.role.value, 'total_deposited': rupees(sum(i['funded_paise'] for i in view['projects'])),
            'locked_in_escrow': rupees(view['escrow_paise']), 'in_escrow': rupees(view['escrow_paise']),
            'total_released': rupees(int(released)), 'total_earned': rupees(view['earned_available_paise']),
            'total_refunded': rupees(view['refund_entitlement_paise']), 'bank_credit': 'UNVERIFIED',
            'transactions': transactions}
