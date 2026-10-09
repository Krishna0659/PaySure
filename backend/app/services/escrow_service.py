from app.core.amounts import paise, rupees
from app.services.accounting import project_balance
from datetime import datetime, timezone
from fastapi import HTTPException
from app.core.money import require_money_enabled
from app.core.policy import (
    invoice_for,
    milestone_for,
    escrow_for,
    atomic_command,
    authorize,
    require_active_project,
    transition,
    require_admin,
)
from app.models import (
    Escrow,
    EscrowStatus,
    InvoiceStatus,
    Milestone,
    MilestoneStatus,
    Payment,
    PaymentStatus,
)


def get_escrow_by_invoice(db, invoice_id, *, actor=None):
    invoice = invoice_for(db, invoice_id, actor)
    if invoice.escrow is None:
        raise HTTPException(404, "Escrow not found for this invoice")
    return invoice.escrow


def get_escrow_by_id(db, escrow_id, *, actor=None):
    return escrow_for(db, escrow_id, actor)


def _ensure_escrow(db, invoice):
    escrow = db.query(Escrow).filter(Escrow.invoice_id == invoice.id).first()
    if escrow is None:
        escrow = Escrow(
            invoice_id=invoice.id,
            total_amount=invoice.total_amount,
            currency=invoice.currency,
            status=EscrowStatus.created,
        )
        db.add(escrow)
        db.flush()
    return escrow


@atomic_command
def create_escrow(db, data, *, actor=None):
    invoice = invoice_for(db, data.invoice_id, actor, "client", lock=True)
    if invoice.status != InvoiceStatus.sent:
        raise HTTPException(409, "Only sent invoices may start funding")
    # Totals/participants are authoritative on the invoice, never an internal DTO.
    if data.total_amount != invoice.total_amount or data.currency != invoice.currency:
        raise HTTPException(400, "Escrow terms must match invoice")
    return _ensure_escrow(db, invoice)


def _activate_funding(db, invoice, escrow):
    if invoice.status != InvoiceStatus.sent:
        raise HTTPException(409, "Only sent invoices may be funded")
    milestones = (
        db.query(Milestone)
        .filter(Milestone.invoice_id == invoice.id)
        .order_by(Milestone.order, Milestone.id)
        .all()
    )
    if not milestones or any(m.status != MilestoneStatus.pending for m in milestones):
        raise HTTPException(409, "Funding requires pending milestones")
    if sum(paise(m.amount) for m in milestones) != paise(invoice.total_amount):
        raise HTTPException(409, "Milestone totals must equal the binding invoice amount")
    transition(escrow, "escrow.fund", EscrowStatus.funded)
    escrow.funded_at = datetime.now(timezone.utc)
    transition(
        invoice,
        "invoice.fund",
        InvoiceStatus.in_progress if invoice.freelancer_id else InvoiceStatus.funded,
    )
    if invoice.freelancer_id:
        from app.services.invoice_service import eligible_user
        from app.models import UserRole

        eligible_user(db, invoice.freelancer_id, UserRole.freelancer)
        transition(milestones[0], "milestone.activate", MilestoneStatus.in_progress)


@atomic_command
def fund_escrow(db, invoice_id, *, actor=None, payment_id=None):
    """Client capture or a verified provider event must reference a captured deposit."""
    require_money_enabled("funding", db=db)
    from app.services.webhook_service import VerifiedWebhook, provider_invoice

    if isinstance(actor, VerifiedWebhook):
        invoice = provider_invoice(db, actor, invoice_id, "payment.captured")
    else:
        invoice = invoice_for(db, invoice_id, actor, "client", lock=True)
    escrow = _ensure_escrow(db, invoice)
    payment = (
        db.query(Payment)
        .filter(
            Payment.id == payment_id,
            Payment.escrow_id == escrow.id,
            Payment.status == PaymentStatus.captured,
        )
        .first()
    )
    if payment is None:
        raise HTTPException(403, "A verified captured payment is required")
    if isinstance(
        actor, VerifiedWebhook
    ) and payment.razorpay_order_id != actor.entity.get("order_id"):
        raise HTTPException(403, "Provider event is not bound to this payment")
    if payment.amount != invoice.total_amount or payment.currency != invoice.currency:
        raise HTTPException(
            409, "Stored payment no longer matches binding invoice terms"
        )
    _activate_funding(db, invoice, escrow)
    # Existing wallet accounting semantics are tracked separately from project policy.
    from app.services.wallet_service import _credit_captured_escrow

    _credit_captured_escrow(db, invoice, payment.amount, payment)
    from app.services.durable_work import enqueue
    for recipient in (invoice.client_id,invoice.freelancer_id):
        enqueue(db,invoice,recipient,f'funded:{payment.id}:{recipient}','funding confirmed')
    return escrow


@atomic_command
def fund_from_wallet(db, invoice_id, *, actor=None):
    require_money_enabled("funding", db=db)
    invoice = invoice_for(db, invoice_id, actor, "client", lock=True)
    from app.services.wallet_service import _lock_project_funds

    escrow = _ensure_escrow(db, invoice)
    _activate_funding(db, invoice, escrow)
    _lock_project_funds(db, invoice)
    return invoice


def _release_approved(db, milestone, invoice):
    require_active_project(db, invoice, milestone)
    transition(milestone, "milestone.release", MilestoneStatus.released)
    milestone.released_at = datetime.now(timezone.utc)
    escrow = invoice.escrow
    value = paise(milestone.amount)
    if value > project_balance(db, invoice.id):
        raise HTTPException(409, "Release exceeds verified remaining escrow")
    escrow.released_amount = rupees(paise(escrow.released_amount, zero=True) + value)
    from app.services.wallet_service import _release_project_funds
    _release_project_funds(db, invoice, milestone)
    from app.services.settlement_service import refresh_state
    refresh_state(db, invoice)
    from app.services.durable_work import enqueue
    for recipient in (invoice.client_id,invoice.freelancer_id):
        enqueue(db,invoice,recipient,f'released:{milestone.id}:{recipient}','earned entitlement released')
    return escrow


@atomic_command
def release_milestone_payment(db, milestone_id, *, actor=None):
    require_money_enabled("release", db=db)
    milestone, invoice = milestone_for(db, milestone_id, actor, "client", lock=True)
    if milestone.status == MilestoneStatus.released:
        from app.models.journal import JournalOperation
        if db.query(JournalOperation).filter_by(operation_key=f"release:{milestone.id}").first():
            return invoice.escrow
    return _release_approved(db, milestone, invoice)


@atomic_command
def refund_escrow(db, invoice_id, amount, *, actor=None):
    require_money_enabled("refund", db=db)
    require_admin(db, actor)
    invoice_for(db, invoice_id, actor, "admin", lock=True)
    raise HTTPException(
        409, "Arbitrary refunds are disabled; use a reviewed dispute decision"
    )


def _refund_disputed_milestone(db, invoice, milestone):
    escrow = invoice.escrow
    amount = paise(milestone.amount)
    remaining = project_balance(db, invoice.id)
    if amount <= 0 or amount > remaining:
        raise HTTPException(409, "Dispute refund does not fit available escrow")
    escrow.refunded_amount = rupees(paise(escrow.refunded_amount, zero=True) + amount)
    transition(
        escrow,
        "escrow.refund",
        (
            EscrowStatus.refunded
            if amount == remaining
            else EscrowStatus.partially_released
        ),
    )
    from app.services.wallet_service import _refund_project_funds

    _refund_project_funds(db, invoice, rupees(amount), operation_key=f"dispute-refund:{milestone.id}")
