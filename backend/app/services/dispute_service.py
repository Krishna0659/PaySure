from datetime import datetime, timezone, timedelta
from app.core.config import settings
from fastapi import HTTPException
from app.core.money import require_money_enabled
from app.core.policy import (
    invoice_for,
    milestone_for,
    atomic_command,
    transition,
    actor_user,
    require_admin,
    require_active_project,
    has_open_dispute,
)
from app.models import (
    Dispute,
    DisputeStatus,
    Milestone,
    MilestoneStatus,
    Invoice,
    InvoiceStatus,
    EscrowStatus,
    UserRole,
    SecurityEvent,
)


def get_dispute_by_id(db, dispute_id, *, actor=None):
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if dispute is None:
        raise HTTPException(404, "Dispute not found")
    invoice_for(db, dispute.milestone.invoice_id, actor)
    return dispute


def get_all_disputes(db, skip=0, limit=50, *, actor=None):
    require_admin(db, actor)
    return db.query(Dispute).offset(skip).limit(limit).all()


def get_disputes_for_user(db, *, actor=None):
    user = actor_user(db, actor)
    query = db.query(Dispute).join(Milestone).join(Invoice)
    if user.role != UserRole.admin:
        query = query.filter(
            (Invoice.client_id == user.id) | (Invoice.freelancer_id == user.id)
        )
    return query.all()


@atomic_command
def raise_dispute(db, data, *, actor=None):
    milestone, invoice = milestone_for(
        db, data.milestone_id, actor, "client", lock=True
    )
    require_active_project(db, invoice, milestone)
    if db.query(Dispute.id).filter(Dispute.milestone_id == milestone.id).first():
        raise HTTPException(409, "A dispute already exists for this milestone")
    transition(milestone, "milestone.dispute", MilestoneStatus.disputed)
    invoice.status = InvoiceStatus.disputed
    invoice.escrow.status = EscrowStatus.disputed
    dispute = Dispute(
        milestone_id=milestone.id,
        raised_by_id=actor.user_id,
        reason=data.reason,
        description=data.description,
        status=DisputeStatus.open,
        evidence_deadline=datetime.now(timezone.utc)+timedelta(hours=settings.DISPUTE_EVIDENCE_HOURS),
        decision_deadline=datetime.now(timezone.utc)+timedelta(days=settings.DISPUTE_DECISION_DAYS),
    )
    db.add(dispute)
    db.flush()
    from app.services.durable_work import enqueue
    from app.models import DurableJob
    for recipient in (invoice.client_id,invoice.freelancer_id):
        enqueue(db,invoice,recipient,f'dispute:{dispute.id}:{recipient}','dispute opened')
    db.add(DurableJob(operation_key=f'case-escalation:{dispute.id}',kind='case_escalation',payload={'case_id':str(dispute.id)},available_at=dispute.decision_deadline))
    return dispute


def _locked_dispute(db, dispute_id, actor):
    require_admin(db, actor)
    invoice_id = (
        db.query(Milestone.invoice_id)
        .join(Dispute)
        .filter(Dispute.id == dispute_id)
        .scalar()
    )
    if invoice_id is None:
        raise HTTPException(404, "Dispute not found")
    invoice = invoice_for(db, invoice_id, actor, "admin", lock=True)
    dispute = (
        db.query(Dispute).filter(Dispute.id == dispute_id).populate_existing().one()
    )
    return dispute, invoice


@atomic_command
def review_dispute(db, dispute_id, *, actor=None):
    dispute, invoice = _locked_dispute(db, dispute_id, actor)
    transition(dispute, "dispute.review", DisputeStatus.under_review)
    db.add(
        SecurityEvent(
            action="dispute.review",
            actor=str(actor.user_id),
            target_id=str(dispute.id),
            reason="Started dispute review",
        )
    )
    return dispute


@atomic_command
def resolve_dispute(db, dispute_id, data, *, actor=None):
    require_money_enabled("dispute settlement", db=db)
    dispute, invoice = _locked_dispute(db, dispute_id, actor)
    from app.services.settlement_service import allocate, refresh_state
    from app.models import ProjectEvent
    from app.core.amounts import paise
    if dispute.status != DisputeStatus.under_review:
        raise HTTPException(409, "A reviewed open case is required; resolved cases cannot reopen")
    if dispute.evidence_deadline is None or dispute.evidence_deadline > datetime.now(timezone.utc):
        raise HTTPException(409, "Evidence window remains open or legacy policy needs review")
    milestone = dispute.milestone
    total = paise(milestone.amount)
    release = data.release_paise
    refund = data.refund_paise
    if release is None and refund is None:
        if data.status == DisputeStatus.resolved:
            raise HTTPException(400, "Split decisions require explicit allocations")
        release, refund = (total, 0) if data.status == DisputeStatus.resolved_release else (0, total)
    if release is None or refund is None or release + refund != total:
        raise HTTPException(400, "Decision must conserve the milestone allocation")
    expected = DisputeStatus.resolved if release and refund else (DisputeStatus.resolved_release if release else DisputeStatus.resolved_refund)
    if data.status != expected:
        raise HTTPException(400, "Decision label does not match awarded amounts")
    evidence = db.query(ProjectEvent).filter(ProjectEvent.id.in_(data.evidence_ids), ProjectEvent.milestone_id==milestone.id, ProjectEvent.kind=='dispute.evidence').all()
    if len(evidence) != len(set(data.evidence_ids)):
        raise HTTPException(400, "Evidence references must belong to this case")
    allocate(db, invoice, milestone, release, refund, actor, data.admin_notes or "Reviewed case decision", f"decision:{dispute.id}", dispute=dispute, evidence_ids=[str(e.id) for e in evidence])
    dispute.status=expected
    dispute.admin_notes=data.admin_notes
    dispute.resolved_by_id=actor.user_id
    dispute.resolved_at=datetime.now(timezone.utc)
    db.flush()
    refresh_state(db,invoice)
    db.add(SecurityEvent(action="dispute.resolve",actor=str(actor.user_id),target_id=str(dispute.id),reason="Immutable allocated decision recorded"))
    from app.services.durable_work import enqueue
    for recipient in (invoice.client_id,invoice.freelancer_id):
        enqueue(db,invoice,recipient,f'decision:{dispute.id}:{recipient}','case decision recorded')
    return dispute


@atomic_command
def case_evidence(db,dispute_id,content,*,actor):
    dispute=get_dispute_by_id(db,dispute_id,actor=actor)
    invoice=invoice_for(db,dispute.milestone.invoice_id,actor,"participant",lock=True)
    db.refresh(dispute)
    if dispute.status not in (DisputeStatus.open,DisputeStatus.under_review) or (dispute.evidence_deadline and dispute.evidence_deadline<datetime.now(timezone.utc)):
        raise HTTPException(409,"Evidence window is closed")
    from app.services.settlement_service import record
    return record(db,invoice,actor,'dispute.evidence',{'case_id':str(dispute.id),'content':content},dispute.milestone)


@atomic_command
def appeal_case(db,dispute_id,reason,*,actor):
    dispute=get_dispute_by_id(db,dispute_id,actor=actor)
    invoice=invoice_for(db,dispute.milestone.invoice_id,actor,"participant",lock=True)
    if dispute.status not in (DisputeStatus.resolved,DisputeStatus.resolved_release,DisputeStatus.resolved_refund):
        raise HTTPException(409,"Only resolved decisions may be appealed")
    from app.services.settlement_service import record
    return record(db,invoice,actor,'dispute.appeal',{'case_id':str(dispute.id),'reason':reason,'financial_effect':'none; independent review and compensating decision required'},dispute.milestone)


def update_dispute_status(db, dispute_id, new_status, *, actor=None):
    if new_status != DisputeStatus.under_review:
        raise HTTPException(400, "Use a named dispute command")
    return review_dispute(db, dispute_id, actor=actor)
