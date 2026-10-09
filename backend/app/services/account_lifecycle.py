from datetime import datetime,timezone,timedelta
from fastapi import HTTPException
from app.models import User,Invoice,Milestone,Message,ClosureRequest,SettlementIntent,RiskHold,SecurityEvent,LegacyQuarantine,Dispute,CommercialTerms
from app.core.policy import actor_user,require_admin,atomic_command
from app.core.security import require_recent_mfa
from app.core.config import settings
from app.services.accounting import balance,project_balance


def closure_blockers(db,user):
    blockers=[]
    invoices=db.query(Invoice).filter((Invoice.client_id==user.id)|(Invoice.freelancer_id==user.id)).all()
    if any(i.status not in ('completed','cancelled') for i in invoices):blockers.append('Projects must complete or be cancelled through settlement rules')
    if balance(db,f'entitlement:{user.id}'):blockers.append('Earned entitlement remains unsettled')
    if any(project_balance(db,i.id) or balance(db,f'refund:{i.id}') for i in invoices):blockers.append('Project or refund allocation remains unsettled')
    if db.query(SettlementIntent.id).filter(SettlementIntent.user_id==user.id,SettlementIntent.status.in_(['reserved','sending','pending','unknown'])).first():blockers.append('Provider operation is pending or unknown')
    if db.query(RiskHold.id).filter_by(user_id=user.id).first():blockers.append('Risk investigation requires retention')
    if any(i.escrow and db.get(LegacyQuarantine,i.escrow.id) for i in invoices):blockers.append('Legacy financial reconciliation remains unverified')
    from app.models import Wallet
    wallet=db.query(Wallet).filter_by(user_id=user.id).first()
    if wallet and db.get(LegacyQuarantine,wallet.id):blockers.append('Legacy wallet reconciliation remains unverified')
    return blockers

@atomic_command
def request_closure(db,*,actor):
    user=actor_user(db,actor);require_recent_mfa(dict(actor.claims or {}),user)
    db.query(User).filter_by(id=user.id).with_for_update().one()
    item=db.query(ClosureRequest).filter_by(user_id=user.id).first()
    if item and item.status=='completed':raise HTTPException(409,'Account already closed')
    if not item:item=ClosureRequest(user_id=user.id,status="retention_review",blockers=[]);db.add(item)
    blockers=closure_blockers(db,user)
    item.blockers=blockers;item.status='blocked' if blockers else 'retention_review'
    item.policy_reference=settings.PRIVACY_RETENTION_APPROVAL_REF or None
    if settings.PRIVACY_RETENTION_APPROVED and settings.PROFILE_RETENTION_DAYS is not None:
        item.eligible_after=datetime.now(timezone.utc)+timedelta(days=settings.PROFILE_RETENTION_DAYS)
    db.add(SecurityEvent(action='account.closure_requested',actor=str(user.id),target_id=str(user.id),reason='Settlement and approved retention policy required'))
    return item

@atomic_command
def complete_closure(db,user_id,*,actor):
    admin=require_admin(db,actor)
    user=db.query(User).filter_by(id=user_id).with_for_update().one_or_none()
    if user is None:raise HTTPException(404,'User not found')
    item=db.query(ClosureRequest).filter_by(user_id=user.id).first()
    if not item or item.status=='completed':raise HTTPException(409,'Pending closure request required')
    if closure_blockers(db,user):raise HTTPException(409,'Financial obligations or investigations still require the account')
    if not settings.PRIVACY_RETENTION_APPROVED or not settings.PRIVACY_RETENTION_APPROVAL_REF or not item.eligible_after or item.eligible_after>datetime.now(timezone.utc):
        raise HTTPException(409,'Approved retention period has not elapsed')
    user.is_active=False;user.full_name='Closed account';user.email=f'closed-{user.id.hex}@example.com';user.phone=None;user.hashed_password=None
    # Retain the disabled identity binding to prevent a new account from being
    # provisioned by the same Clerk identity. No financial FK is removed.
    item.status='completed';item.completed_at=datetime.now(timezone.utc)
    item.policy_reference=settings.PRIVACY_RETENTION_APPROVAL_REF
    db.add(SecurityEvent(action='account.pseudonymized',actor=str(admin.id),target_id=str(user.id),reason='Profile pseudonymized under approved retention policy; financial/evidence records retained'))
    return item

@atomic_command
def export_account(db,*,actor):
    user=actor_user(db,actor);require_recent_mfa(dict(actor.claims or {}),user)
    from app.schemas.invoice import InvoiceDetailResponse
    from app.schemas.message import MessageResponse
    invoices=db.query(Invoice).filter((Invoice.client_id==user.id)|(Invoice.freelancer_id==user.id)).all()
    ids=[i.id for i in invoices]
    messages=db.query(Message).filter(Message.invoice_id.in_(ids)).all()
    result={'profile':{key:getattr(user,key) for key in ('id','full_name','email','phone','role','created_at')},'projects':[{'id':str(i.id),'title':i.title,'status':i.status.value,'total_amount':str(i.total_amount),'currency':i.currency} for i in invoices],
            'messages':[{'id':m.id,'invoice_id':m.invoice_id,'sender_id':m.sender_id,'content':m.content,'created_at':m.created_at} for m in messages],
            'retention_notice':'Financial records, case evidence and disabled identity binding are retained under the approved policy. This export omits credentials and other users contact details.'}
    db.add(SecurityEvent(action='account.exported',actor=str(user.id),target_id=str(user.id),reason='Authenticated account export generated'))
    return result
