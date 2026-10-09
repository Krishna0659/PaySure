from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from app.models import (
    Application,
    ApplicationStatus,
    InvoiceStatus,
    Milestone,
    MilestoneStatus,
    UserRole,
)
from app.core.policy import (
    actor_user,
    invoice_for,
    atomic_command,
    transition,
    has_open_dispute,
)
from app.services.invoice_service import eligible_user


def _open_project(db, invoice):
    if (
        invoice.status != InvoiceStatus.funded
        or invoice.freelancer_id is not None
        or not invoice.escrow
        or invoice.escrow.status != "funded"
        or has_open_dispute(db, invoice.id)
    ):
        raise HTTPException(
            409, "Applications require an unassigned funded project without disputes"
        )
    eligible_user(db, invoice.client_id, UserRole.client)


@atomic_command
def apply_to_invoice(db, invoice_id, proposal_text=None, *, actor=None):
    from app.models import Invoice

    user = actor_user(db, actor, write=True)
    if user.role != UserRole.freelancer:
        raise HTTPException(403, "Only eligible freelancers can apply")
    # Applying is the one command allowed without prior project participation.
    invoice = (
        db.query(Invoice)
        .filter(Invoice.id == invoice_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if invoice is None:
        raise HTTPException(404, "Project not found")
    _open_project(db, invoice)
    if user.id in (invoice.client_id, invoice.freelancer_id):
        raise HTTPException(403, "Project participants cannot apply")
    if (
        db.query(Application.id)
        .filter(
            Application.invoice_id == invoice_id, Application.freelancer_id == user.id
        )
        .first()
    ):
        raise HTTPException(
            409, "An application already exists for this freelancer and project"
        )
    application = Application(
        invoice_id=invoice_id,
        freelancer_id=user.id,
        proposal_text=proposal_text,
        status=ApplicationStatus.pending,
    )
    db.add(application)
    # The project lock serializes writers; the database pair uniqueness is the backstop.
    db.flush()
    return application


def get_applications_for_invoice(db, invoice_id, *, actor=None):
    user = actor_user(db, actor)
    invoice_for(
        db, invoice_id, actor, "admin" if user.role == UserRole.admin else "client"
    )
    return (
        db.query(Application)
        .filter(Application.invoice_id == invoice_id)
        .order_by(Application.created_at)
        .all()
    )


def get_my_applications(db, *, actor=None):
    user = actor_user(db, actor)
    if user.role != UserRole.freelancer:
        raise HTTPException(403, "Only freelancers have applications")
    return (
        db.query(Application)
        .filter(Application.freelancer_id == user.id)
        .order_by(Application.created_at.desc())
        .all()
    )


def _locked_application(db, application_id, actor):
    invoice_id = (
        db.query(Application.invoice_id)
        .filter(Application.id == application_id)
        .scalar()
    )
    if invoice_id is None:
        raise HTTPException(404, "Application not found")
    invoice = invoice_for(db, invoice_id, actor, "client", lock=True)
    application = (
        db.query(Application)
        .filter(Application.id == application_id)
        .with_for_update()
        .populate_existing()
        .one()
    )
    return application, invoice


@atomic_command
def approve_application(db, application_id, *, actor=None):
    application, invoice = _locked_application(db, application_id, actor)
    _open_project(db, invoice)
    eligible_user(db, application.freelancer_id, UserRole.freelancer)
    transition(application, "application.accept", ApplicationStatus.accepted)
    invoice.freelancer_id = application.freelancer_id
    transition(invoice, "invoice.assign", InvoiceStatus.in_progress)
    first = (
        db.query(Milestone)
        .filter(Milestone.invoice_id == invoice.id)
        .order_by(Milestone.order, Milestone.id)
        .first()
    )
    if first is None or first.status != MilestoneStatus.pending:
        raise HTTPException(
            409, "Project requires pending milestones before assignment"
        )
    transition(first, "milestone.activate", MilestoneStatus.in_progress)
    for other in (
        db.query(Application)
        .filter(
            Application.invoice_id == invoice.id,
            Application.id != application.id,
            Application.status == ApplicationStatus.pending,
        )
        .all()
    ):
        transition(other, "application.reject", ApplicationStatus.rejected)
    # Assignment, acceptance, activation and all rejections commit together.
    return application


@atomic_command
def reject_application(db, application_id, *, actor=None):
    application, invoice = _locked_application(db, application_id, actor)
    _open_project(db, invoice)
    transition(application, "application.reject", ApplicationStatus.rejected)
    return application
