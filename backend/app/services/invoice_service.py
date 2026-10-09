import uuid
import hashlib
import json
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import or_
from app.models import Invoice, InvoiceStatus, User, UserRole, Amendment
from app.schemas.invoice import InvoiceCreate, InvoiceUpdate
from app.schemas.amendment import AmendmentCreate
from app.core.policy import (
    actor_user,
    authorize,
    invoice_for,
    atomic_command,
    require_editable_terms,
    require_active_project,
    transition,
    require_admin,
)


def get_invoice_by_id(db, invoice_id, *, actor=None):
    return invoice_for(db, invoice_id, actor)


def get_invoices_for_user(db, *, actor=None):
    user = actor_user(db, actor)
    query = db.query(Invoice)
    if user.role != UserRole.admin:
        query = query.filter(
            or_(Invoice.client_id == user.id, Invoice.freelancer_id == user.id)
        )
    return query.order_by(Invoice.created_at.desc()).all()


def marketplace_query(db):
    from app.models import Escrow, EscrowStatus

    return (
        db.query(Invoice)
        .join(Escrow)
        .join(User, User.id == Invoice.client_id)
        .filter(
            Invoice.status == InvoiceStatus.funded,
            Invoice.freelancer_id.is_(None),
            Escrow.status == EscrowStatus.funded,
            User.is_active.is_(True),
            User.role == UserRole.client,
            User.is_onboarded.is_(True),
        )
    )


def list_marketplace(db):
    return marketplace_query(db).order_by(Invoice.created_at.desc()).all()


def get_marketplace_project(db, invoice_id):
    invoice = marketplace_query(db).filter(Invoice.id == invoice_id).first()
    if invoice is None:
        raise HTTPException(404, "Open funded project not found")
    return invoice


def eligible_user(db, user_id, role):
    user = db.query(User).filter(User.id == user_id).populate_existing().first()
    if not user or not user.is_active or not user.is_onboarded or user.role != role:
        raise HTTPException(403, f"An active onboarded {role.value} is required")
    return user


@atomic_command
def create_invoice(db, data: InvoiceCreate, *, actor=None):
    user = actor_user(db, actor, write=True)
    if user.role == UserRole.client:
        if data.client_id not in (None, user.id):
            raise HTTPException(403, "Cannot create a project for another client")
        client_id, freelancer_id = user.id, None
    elif user.role == UserRole.freelancer:
        eligible_user(db, data.client_id, UserRole.client)
        client_id, freelancer_id = data.client_id, user.id
    else:
        raise HTTPException(
            403, "Admins do not create projects on behalf of participants"
        )
    invoice = Invoice(
        invoice_number=f"INV-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:16]}",
        created_by_id=user.id,
        title=data.title,
        description=data.description,
        public_summary=data.public_summary,
        total_amount=data.total_amount,
        currency=data.currency,
        due_date=data.due_date,
        client_id=client_id,
        freelancer_id=freelancer_id,
        status=InvoiceStatus.draft,
    )
    db.add(invoice)
    db.flush()
    from app.models import CommercialTerms
    from app.core.amounts import paise
    db.add(CommercialTerms(invoice_id=invoice.id,version=1,gross_paise=paise(invoice.total_amount),platform_fee_paise=0,net_before_withholding_paise=paise(invoice.total_amount),tax_policy_reference='UNAPPROVED',document_reference=invoice.invoice_number))
    return invoice


@atomic_command
def update_invoice(db, invoice_id, data: InvoiceUpdate, *, actor=None):
    invoice = invoice_for(db, invoice_id, actor, "owner", lock=True)
    require_editable_terms(db, invoice)
    # Revalidate even model_construct/different DTO input at an internal command boundary.
    changes = InvoiceUpdate.model_validate(
        data.model_dump(exclude_unset=True)
    ).model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(invoice, key, value)
    return invoice


@atomic_command
def send_invoice(db, invoice_id, *, actor=None):
    invoice = invoice_for(db, invoice_id, actor, "owner", lock=True)
    require_editable_terms(db, invoice)
    eligible_user(db, invoice.client_id, UserRole.client)
    transition(invoice, "invoice.send", InvoiceStatus.sent)
    return invoice


@atomic_command
def assign_freelancer(db, invoice_id, freelancer_id, *, actor=None):
    invoice = invoice_for(db, invoice_id, actor, "client", lock=True)
    require_editable_terms(db, invoice)
    if invoice.freelancer_id is not None:
        raise HTTPException(
            409, "Participant already assigned; reassignment is disabled"
        )
    eligible_user(db, freelancer_id, UserRole.freelancer)
    invoice.freelancer_id = freelancer_id
    return invoice


@atomic_command
def cancel_invoice(db, invoice_id, *, actor=None):
    invoice = invoice_for(db, invoice_id, actor, "participant", lock=True)
    if invoice.status == 'funded' and invoice.freelancer_id is None:
        from app.services.settlement_service import cancel_unassigned
        return cancel_unassigned(db,invoice_id,actor=actor)
    require_editable_terms(db, invoice)
    transition(invoice, "invoice.cancel", InvoiceStatus.cancelled)
    return invoice


@atomic_command
def terminate_invoice(db, invoice_id, *, actor=None):
    invoice_for(db, invoice_id, actor, "client", lock=True)
    raise HTTPException(
        409, "Funded cancellation is disabled pending settlement rules (milestone 6)"
    )


@atomic_command
def delete_invoice(db, invoice_id, *, actor=None):
    require_admin(db, actor)
    invoice_for(db, invoice_id, actor, "admin", lock=True)
    raise HTTPException(
        409,
        "Project deletion is disabled; preserve records and use cancellation before funding",
    )


def _fingerprint(invoice):
    data = {
        "client": str(invoice.client_id),
        "freelancer": str(invoice.freelancer_id),
        "amount": str(invoice.total_amount),
        "currency": invoice.currency,
        "description": invoice.description,
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "milestones": sorted(
            (str(m.id), str(m.status), str(m.amount)) for m in invoice.milestones
        ),
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


@atomic_command
def propose_amendment(db, invoice_id, data: AmendmentCreate, *, actor=None):
    invoice = invoice_for(db, invoice_id, actor, "participant", lock=True)
    require_active_project(db, invoice)
    if not invoice.client_id or not invoice.freelancer_id:
        raise HTTPException(409, "Both parties must be assigned before an amendment")
    changes = AmendmentCreate.model_validate(
        data.model_dump(exclude_unset=True)
    ).model_dump(mode="json", exclude_unset=True)
    amendment = Amendment(
        invoice_id=invoice.id,
        proposed_by_id=actor.user_id,
        changes=changes,
        base_fingerprint=_fingerprint(invoice),
        status="pending",
    )
    db.add(amendment)
    db.flush()
    return amendment


def get_amendments(db, invoice_id, *, actor=None):
    invoice_for(db, invoice_id, actor)
    return db.query(Amendment).filter(Amendment.invoice_id == invoice_id).all()


@atomic_command
def decide_amendment(db, amendment_id, *, accept: bool, actor=None):
    invoice_id = (
        db.query(Amendment.invoice_id).filter(Amendment.id == amendment_id).scalar()
    )
    if invoice_id is None:
        raise HTTPException(404, "Amendment not found")
    invoice = invoice_for(db, invoice_id, actor, "participant", lock=True)
    require_active_project(db, invoice)
    amendment = (
        db.query(Amendment)
        .filter(Amendment.id == amendment_id)
        .populate_existing()
        .one()
    )
    if amendment.status != "pending" or amendment.proposed_by_id == actor.user_id:
        raise HTTPException(
            409, "Only the other participant may decide a pending amendment"
        )
    eligible_user(
        db,
        amendment.proposed_by_id,
        (
            UserRole.client
            if amendment.proposed_by_id == invoice.client_id
            else UserRole.freelancer
        ),
    )
    if accept:
        if amendment.base_fingerprint != _fingerprint(invoice):
            raise HTTPException(409, "Project changed; propose a new amendment")
        values = AmendmentCreate.model_validate(amendment.changes).model_dump(
            exclude_unset=True
        )
        for key, value in values.items():
            setattr(invoice, key, value)
    amendment.status = "accepted" if accept else "rejected"
    amendment.decided_by_id = actor.user_id
    amendment.decided_at = datetime.now(timezone.utc)
    return amendment


@atomic_command
def create_project(db,data,*,actor=None):
    from app.core.amounts import paise
    from app.schemas.invoice import ProjectCreate
    from app.schemas.milestone import MilestoneCreate
    from app.services.milestone_service import create_milestone
    data=ProjectCreate.model_validate(data.model_dump())
    if sum(paise(m.amount) for m in data.milestones)!=paise(data.total_amount):
        raise HTTPException(400,'Milestone amounts must equal the project total')
    invoice=create_invoice(db,InvoiceCreate.model_validate(data.model_dump(exclude={'milestones'})),actor=actor)
    for order,milestone in enumerate(data.milestones,1):
        create_milestone(db,MilestoneCreate(invoice_id=invoice.id,order=order,**milestone.model_dump()),actor=actor)
    send_invoice(db,invoice.id,actor=actor)
    return invoice
