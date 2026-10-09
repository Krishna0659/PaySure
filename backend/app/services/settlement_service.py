"""Conserved allocations, mutual exits and immutable settlement decisions."""
import hashlib, json
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from app.models import Invoice, Milestone, Dispute, ProjectEvent, SettlementDecision, ExitRequest
from app.core.amounts import paise, rupees
from app.core.policy import atomic_command, invoice_for, has_open_dispute
from app.core.money import require_money_enabled
from app.core.config import settings
from app.services.accounting import post, project_balance

TERMINAL=('released','refunded','settled')


def history(db, invoice_id, actor):
    invoice_for(db,invoice_id,actor)
    return db.query(ProjectEvent).filter_by(invoice_id=invoice_id).order_by(ProjectEvent.created_at).all()


def record(db, invoice, actor, kind, payload, milestone=None):
    item=ProjectEvent(invoice_id=invoice.id,milestone_id=milestone.id if milestone else None,actor_id=actor.user_id,kind=kind,payload=payload)
    db.add(item);db.flush()
    return item


def refresh_state(db, invoice):
    db.flush()
    milestones=db.query(Milestone).filter_by(invoice_id=invoice.id).order_by(Milestone.order).all()
    remaining=project_balance(db,invoice.id)
    frozen=has_open_dispute(db,invoice.id)
    escrow=invoice.escrow
    accounted=paise(escrow.released_amount,zero=True)+paise(escrow.refunded_amount,zero=True)+remaining
    if accounted!=paise(escrow.total_amount):
        raise HTTPException(409,'Settlement does not conserve verified project funding')
    if frozen:
        invoice.status='disputed';escrow.status='disputed'
    elif not remaining:
        if any(m.status not in TERMINAL for m in milestones):
            raise HTTPException(409,'Unsettled obligations remain')
        invoice.status='completed' if escrow.released_amount else 'cancelled'
        escrow.status='settled' if escrow.refunded_amount and escrow.released_amount else ('refunded' if escrow.refunded_amount else 'fully_released')
    else:
        invoice.status='in_progress' if invoice.freelancer_id else 'funded'
        escrow.status='partially_released' if escrow.refunded_amount or escrow.released_amount else 'funded'
        if invoice.freelancer_id and not any(m.status in ('in_progress','submitted','approved') for m in milestones):
            next_pending=next((m for m in milestones if m.status=='pending'),None)
            if next_pending: next_pending.status='in_progress'


def allocate(db, invoice, milestone, release, refund, actor, reason, key, *, dispute=None, evidence_ids=None):
    require_money_enabled('settlement', db=db)
    existing=db.query(SettlementDecision).filter_by(operation_key=key).first()
    if existing:
        if existing.release_paise!=release or existing.refund_paise!=refund or existing.reason!=reason:
            raise HTTPException(409,'Settlement operation key conflicts')
        return existing
    if type(release) is not int or type(refund) is not int or min(release,refund)<0 or release+refund<=0:
        raise HTTPException(400,'Invalid settlement allocation')
    if milestone and milestone.status in TERMINAL:
        raise HTTPException(409,'Obligation already settled')
    if milestone and release+refund != paise(milestone.amount):
        raise HTTPException(409,'Decision must allocate the complete milestone obligation')
    if release and not invoice.freelancer_id:
        raise HTTPException(409,'No assigned beneficiary')
    if release+refund>project_balance(db,invoice.id):
        raise HTTPException(409,'Insufficient verified project allocation')
    # A case settlement can only unlock its own allocation. Other entry points
    # cannot use a disputed milestone, including mutual cancellation.
    if milestone and milestone.status=='disputed' and (dispute is None or dispute.milestone_id!=milestone.id):
        raise HTTPException(409,'Allocation is frozen by a dispute')
    entries=[(f'escrow:{invoice.id}','escrow',-release-refund)]
    if release: entries.append((f'entitlement:{invoice.freelancer_id}','entitlement',release))
    if refund: entries.append((f'refund:{invoice.id}','refund',refund))
    post(db,key,str(invoice.id),entries)
    decision=SettlementDecision(invoice_id=invoice.id,milestone_id=milestone.id if milestone else None,dispute_id=dispute.id if dispute else None,adjudicator_id=actor.user_id,reason=reason,evidence_ids=evidence_ids or [],release_paise=release,refund_paise=refund,operation_key=key)
    db.add(decision)
    if milestone:
        milestone.status='settled' if release and refund else ('released' if release else 'refunded')
        milestone.released_at=datetime.now(timezone.utc) if release else None
    invoice.escrow.released_amount=rupees(paise(invoice.escrow.released_amount,zero=True)+release)
    invoice.escrow.refunded_amount=rupees(paise(invoice.escrow.refunded_amount,zero=True)+refund)
    db.flush()
    from app.services.durable_work import enqueue
    for recipient in (invoice.client_id,invoice.freelancer_id):
        enqueue(db,invoice,recipient,f'settlement:{decision.id}:{recipient}','settlement entitlement updated')
    return decision


def exit_fingerprint(db,invoice):
    rows=db.query(Milestone).filter_by(invoice_id=invoice.id).order_by(Milestone.id).all()
    return hashlib.sha256(json.dumps([str(invoice.client_id),str(invoice.freelancer_id),invoice.status,project_balance(db,invoice.id),[(str(m.id),m.status,paise(m.amount),str(m.submitted_at)) for m in rows]],sort_keys=True).encode()).hexdigest()

@atomic_command
def request_exit(db,invoice_id,awards,*,actor):
    invoice=invoice_for(db,invoice_id,actor,'participant',lock=True)
    if invoice.status not in ('funded','in_progress') or has_open_dispute(db,invoice.id):
        raise HTTPException(409,'Resolve contested allocations before proposing an exit')
    milestones=db.query(Milestone).filter_by(invoice_id=invoice.id).all()
    remaining={str(m.id):paise(m.amount) for m in milestones if m.status not in TERMINAL}
    if set(awards)!=set(remaining) or any(type(v) is not int or v<0 or v>remaining[k] for k,v in awards.items()):
        raise HTTPException(400,'Specify an integer paise award for every remaining milestone')
    proposal=ExitRequest(invoice_id=invoice.id,proposer_id=actor.user_id,terms={'awards':awards},fingerprint=exit_fingerprint(db,invoice))
    db.add(proposal);db.flush()
    record(db,invoice,actor,'exit.proposed',{'request_id':str(proposal.id),'awards':awards})
    return proposal

@atomic_command
def accept_exit(db,request_id,*,actor):
    proposal=db.get(ExitRequest,request_id)
    if not proposal: raise HTTPException(404,'Exit request not found')
    invoice=invoice_for(db,proposal.invoice_id,actor,'participant',lock=True)
    db.refresh(proposal)
    if actor.user_id==proposal.proposer_id or proposal.status!='pending':
        raise HTTPException(409,'Other participant must accept a pending proposal')
    if has_open_dispute(db,invoice.id) or proposal.fingerprint!=exit_fingerprint(db,invoice):
        raise HTTPException(409,'Project changed; new agreement is required')
    for milestone_id,release in proposal.terms['awards'].items():
        import uuid
        milestone=db.get(Milestone,uuid.UUID(milestone_id))
        allocate(db,invoice,milestone,release,paise(milestone.amount)-release,actor,'Mutually accepted exit',f'exit:{proposal.id}:{milestone_id}')
    remaining=project_balance(db,invoice.id)
    if remaining:
        allocate(db,invoice,None,0,remaining,actor,'Mutually accepted residual refund',f'exit:{proposal.id}:residual')
    proposal.status='accepted'
    record(db,invoice,actor,'exit.accepted',{'request_id':str(proposal.id)})
    refresh_state(db,invoice)
    return proposal

@atomic_command
def cancel_unassigned(db,invoice_id,*,actor):
    invoice=invoice_for(db,invoice_id,actor,'client',lock=True)
    if invoice.freelancer_id or invoice.status!='funded' or has_open_dispute(db,invoice.id):
        raise HTTPException(409,'Assigned work requires mutual exit or adjudication')
    remaining=project_balance(db,invoice.id)
    if remaining<=0: raise HTTPException(409,'Legacy funds require reconciliation before refund')
    allocate(db,invoice,None,0,remaining,actor,'Client cancelled unassigned funded project',f'cancel:{invoice.id}')
    for milestone in invoice.milestones:
        if milestone.status!='pending': raise HTTPException(409,'Work already started')
        milestone.status='refunded'
    refresh_state(db,invoice)
    return invoice

@atomic_command
def abandonment_notice(db,invoice_id,reason,*,actor):
    invoice=invoice_for(db,invoice_id,actor,'participant',lock=True)
    if invoice.status not in ('funded','in_progress','disputed'): raise HTTPException(409,'Project is not active')
    return record(db,invoice,actor,'abandonment.notice',{'reason':reason,'respond_by':(datetime.now(timezone.utc)+timedelta(days=settings.ABANDONMENT_NOTICE_DAYS)).isoformat(),'policy':'notice-v1-no-automatic-forfeiture'})
