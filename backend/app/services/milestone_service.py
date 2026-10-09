from datetime import datetime, timezone
from fastapi import HTTPException
from app.models import Milestone, MilestoneStatus
from app.schemas.milestone import MilestoneCreate, MilestoneUpdate
from app.core.policy import (
    invoice_for,
    milestone_for,
    atomic_command,
    require_editable_terms,
    require_active_project,
    transition,
)


def get_milestone_by_id(db, milestone_id, *, actor=None):
    return milestone_for(db, milestone_id, actor)[0]


def get_milestones_for_invoice(db, invoice_id, *, actor=None):
    invoice_for(db, invoice_id, actor)
    return (
        db.query(Milestone)
        .filter(Milestone.invoice_id == invoice_id)
        .order_by(Milestone.order)
        .all()
    )


@atomic_command
def create_milestone(db, data: MilestoneCreate, *, actor=None):
    invoice = invoice_for(db, data.invoice_id, actor, "owner", lock=True)
    require_editable_terms(db, invoice)
    milestone = Milestone(**data.model_dump(), status=MilestoneStatus.pending)
    db.add(milestone)
    db.flush()
    return milestone


@atomic_command
def update_milestone(db, milestone_id, data: MilestoneUpdate, *, actor=None):
    milestone, invoice = milestone_for(db, milestone_id, actor, "owner", lock=True)
    require_editable_terms(db, invoice)
    if milestone.status != MilestoneStatus.pending:
        raise HTTPException(409, "Only pre-funding pending milestones may be edited")
    changes = MilestoneUpdate.model_validate(
        data.model_dump(exclude_unset=True)
    ).model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(milestone, key, value)
    return milestone


@atomic_command
def submit_milestone(db, milestone_id, *, actor=None, notes=None):
    milestone, invoice = milestone_for(db, milestone_id, actor, "freelancer", lock=True)
    require_active_project(db, invoice, milestone)
    transition(milestone, "milestone.submit", MilestoneStatus.submitted)
    milestone.submitted_at = datetime.now(timezone.utc)
    milestone.submission_notes = notes
    from app.services.settlement_service import record
    from app.models import ProjectEvent
    version=db.query(ProjectEvent).filter_by(milestone_id=milestone.id,kind='submission').count()+1
    event=record(db,invoice,actor,'submission',{'version':version,'notes':notes},milestone)
    from app.services.durable_work import submitted
    submitted(db,invoice,milestone,event)
    return milestone


@atomic_command
def approve_milestone(db, milestone_id, *, actor=None):
    milestone, invoice = milestone_for(db, milestone_id, actor, "client", lock=True)
    require_active_project(db, invoice, milestone)
    transition(milestone, "milestone.approve", MilestoneStatus.approved)
    milestone.approved_at = datetime.now(timezone.utc)
    return milestone


@atomic_command
def reject_milestone(db, milestone_id, *, actor=None, feedback=None):
    milestone, invoice = milestone_for(db, milestone_id, actor, "client", lock=True)
    require_active_project(db, invoice, milestone)
    from app.models import ProjectEvent
    from app.services.settlement_service import record
    from app.core.config import settings
    from app.models import AgreementPolicy
    policy=db.get(AgreementPolicy,invoice.id)
    limit=policy.terms['revision_limit'] if policy else settings.REVISION_LIMIT
    if db.query(ProjectEvent).filter_by(milestone_id=milestone.id,kind='revision').count() >= limit:
        raise HTTPException(409,'Revision limit reached; use dispute resolution')
    transition(milestone, "milestone.reject", MilestoneStatus.in_progress)
    record(db,invoice,actor,'revision',{'feedback':feedback,'policy':'revision-v1'},milestone)
    # Feedback must not rewrite the binding work description.
    if feedback:
        from app.services.message_service import send_message
        from app.schemas.message import MessageCreate

        send_message(
            db,
            MessageCreate(
                invoice_id=invoice.id,
                content=f"Milestone revision requested ({milestone.title}): {feedback}",
            ),
            actor=actor,
        )
    milestone.submitted_at = None
    return milestone


def check_and_apply_auto_approval(db, milestone):
    """Disabled, including direct worker calls, until durable processing in M7."""
    return milestone


@atomic_command
def dispute_milestone(
    db,
    milestone_id,
    *,
    actor=None,
    reason="Client requested milestone review",
    description=None,
):
    from app.services.dispute_service import raise_dispute
    from app.schemas.dispute import DisputeCreate

    dispute = raise_dispute(
        db,
        DisputeCreate(
            milestone_id=milestone_id, reason=reason, description=description
        ),
        actor=actor,
    )
    return dispute.milestone
