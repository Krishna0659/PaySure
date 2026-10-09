import uuid
from datetime import datetime, timezone, timedelta
from html import escape
from fastapi import HTTPException
from sqlalchemy import or_, and_
from app.core.policy import atomic_command, invoice_for, milestone_for, actor_user, Actor
from app.core.config import settings
from app.core.money import require_money_enabled
from app.models import AgreementPolicy, NotificationOutbox, DurableJob, ProjectEvent, User, Milestone, Dispute, SecurityEvent

POLICY_VERSION='2026-10-v1'

def policy_terms():
    return {'automatic_release':True,'approval_hours':24,'notification_prerequisite':'authenticated_recipient_read','revision_limit':settings.REVISION_LIMIT,'evidence_hours':settings.DISPUTE_EVIDENCE_HOURS,'decision_days':settings.DISPUTE_DECISION_DAYS,'abandonment_days':settings.ABANDONMENT_NOTICE_DAYS,'fees_paise':0,'tax_rules':'UNAPPROVED'}

@atomic_command
def accept_policy(db,invoice_id,version,*,actor):
    invoice=invoice_for(db,invoice_id,actor,'participant',lock=True)
    if version!=POLICY_VERSION or invoice.status not in ('draft','sent','funded','in_progress'):
        raise HTTPException(409,'Policy version unavailable for this project')
    if db.query(ProjectEvent).filter_by(invoice_id=invoice.id,kind='submission').first():
        raise HTTPException(409,'Policy cannot change after submission')
    policy=db.get(AgreementPolicy,invoice.id)
    if not policy:
        policy=AgreementPolicy(invoice_id=invoice.id,version=version,terms=policy_terms());db.add(policy)
    column='client_accepted_at' if actor.user_id==invoice.client_id else 'freelancer_accepted_at'
    if getattr(policy,column) is None: setattr(policy,column,datetime.now(timezone.utc))
    from app.services.settlement_service import record
    record(db,invoice,actor,'policy.accepted',{'version':version,'terms':policy.terms})
    return policy


def enqueue(db,invoice,recipient_id,key,kind,*,submission_id=None):
    if not recipient_id: return None
    existing=db.query(NotificationOutbox).filter_by(operation_key=key).first()
    if existing: return existing
    item=NotificationOutbox(operation_key=key,invoice_id=invoice.id,recipient_id=recipient_id,payload={'kind':kind,'title':invoice.title,'submission_id':str(submission_id) if submission_id else None})
    db.add(item);db.flush()
    return item


def submitted(db,invoice,milestone,event):
    item=enqueue(db,invoice,invoice.client_id,f'submission:{event.id}','submission',submission_id=event.id)
    db.add(DurableJob(operation_key=f'notification-hold:{event.id}',kind='notification_escalation',payload={'notification_id':str(item.id)},available_at=datetime.now(timezone.utc)+timedelta(hours=24)))
    policy=db.get(AgreementPolicy,invoice.id)
    if policy and policy.client_accepted_at and policy.freelancer_accepted_at:
        # Contract clock starts on authenticated in-app acknowledgement, never on
        # merely queued mail or a page view. It remains visibly held until then.
        db.add(DurableJob(operation_key=f'approval:{event.id}',kind='auto_approval',payload={'invoice_id':str(invoice.id),'milestone_id':str(milestone.id),'submission_id':str(event.id),'notification_id':str(item.id),'policy_version':policy.version},status='held'))

@atomic_command
def acknowledge(db,notification_id,*,actor):
    user=actor_user(db,actor)
    item=db.query(NotificationOutbox).filter_by(id=notification_id,recipient_id=user.id).with_for_update().first()
    if not item: raise HTTPException(404,'Notification not found')
    if item.read_at is None:
        item.read_at=datetime.now(timezone.utc)
        item.status='read'
    if item.payload.get('submission_id'):
        job=db.query(DurableJob).filter_by(operation_key=f"approval:{item.payload['submission_id']}").with_for_update().first()
        if job and job.status=='held':
            policy=db.get(AgreementPolicy,item.invoice_id)
            job.available_at=item.read_at+timedelta(hours=policy.terms['approval_hours'])
            job.status='pending'
    return item

@atomic_command
def claim(db,model,*,queued='pending'):
    now=datetime.now(timezone.utc)
    row=db.query(model).filter(model.available_at<=now,or_(model.status==queued,and_(model.status=='processing',model.lease_until<now))).order_by(model.available_at,model.id).with_for_update(skip_locked=True).first()
    if row is None:return None
    row.status='processing';row.attempts+=1;row.lease_until=now+timedelta(seconds=60)
    return row.id,row.attempts

@atomic_command
def fail(db,model,row_id,attempt,error,*,queued='pending'):
    row=db.query(model).filter_by(id=row_id).with_for_update().one()
    if row.status!='processing' or row.attempts!=attempt:return
    row.status='failed' if attempt>=8 else queued
    row.last_error=type(error).__name__
    row.available_at=datetime.now(timezone.utc)+timedelta(seconds=min(3600,2**attempt));row.lease_until=None

@atomic_command
def execute_job(db,row_id,attempt):
    job=db.query(DurableJob).filter_by(id=row_id).with_for_update().one()
    if job.status!='processing' or job.attempts!=attempt:return
    if job.kind=='notification_escalation':
        item=db.get(NotificationOutbox,uuid.UUID(job.payload['notification_id']))
        if item and not item.read_at:
            db.add(SecurityEvent(action='notification.held',actor='system:deadline-worker',target_id=str(item.id),reason='Contractual clock held: recipient has not acknowledged submission'))
        job.status='done';return
    if job.kind=='case_escalation':
        case=db.get(Dispute,uuid.UUID(job.payload['case_id']))
        if case and case.status in ('open','under_review'):
            db.add(SecurityEvent(action='dispute.overdue',actor='system:deadline-worker',target_id=str(case.id),reason='Decision SLA exceeded; allocation remains frozen'))
        job.status='done';return
    if job.kind!='auto_approval':raise ValueError('Unknown job type')
    invoice_id=uuid.UUID(job.payload['invoice_id'])
    # A worker has a narrow accepted contract capability; no fabricated admin or
    # blanket actor bypass. Recheck current active participants and all policy.
    from app.models import Invoice
    invoice=db.query(Invoice).filter_by(id=invoice_id).with_for_update().populate_existing().one()
    milestone=db.get(Milestone,uuid.UUID(job.payload['milestone_id']),populate_existing=True)
    event=db.query(ProjectEvent).filter_by(milestone_id=milestone.id,kind='submission').order_by(ProjectEvent.payload['version'].as_integer().desc()).first()
    policy=db.get(AgreementPolicy,invoice_id)
    notification=db.get(NotificationOutbox,uuid.UUID(job.payload['notification_id']))
    if milestone.status=='disputed':
        raise HTTPException(409,'Allocation is frozen by a dispute')
    if not event or str(event.id)!=job.payload['submission_id'] or milestone.status not in ('submitted','approved'):
        job.status='obsolete';return
    if not policy or not policy.client_accepted_at or not policy.freelancer_accepted_at or policy.version!=job.payload['policy_version'] or not notification.read_at:
        job.status='held';return
    deadline=notification.read_at+timedelta(hours=policy.terms['approval_hours'])
    if datetime.now(timezone.utc)<deadline:
        job.status='pending';job.available_at=deadline;return
    from app.core.policy import require_active_project
    require_active_project(db,invoice,milestone)
    for user_id in (invoice.client_id,invoice.freelancer_id):
        user=db.get(User,user_id,populate_existing=True)
        if not user or not user.is_active:raise HTTPException(409,'Participant account is held')
    require_money_enabled('contractual automatic release', db=db)
    from app.services.escrow_service import _release_approved
    milestone.status='approved';milestone.approved_at=datetime.now(timezone.utc)
    _release_approved(db,milestone,invoice)
    job.status='done';job.lease_until=None;job.last_error=None


def run_job_once(db):
    claimed=claim(db,DurableJob)
    if not claimed:return False
    try:execute_job(db,*claimed)
    except Exception as error:fail(db,DurableJob,*claimed,error)
    return True


def send_email(recipient,subject,body):
    if settings.EMAIL_PROVIDER!='sendgrid' or not settings.SENDGRID_API_KEY or not settings.EMAIL_FROM:
        raise RuntimeError('SendGrid provider configuration required; notification remains queued')
    import sendgrid
    from sendgrid.helpers.mail import Mail
    response=sendgrid.SendGridAPIClient(api_key=settings.SENDGRID_API_KEY).send(Mail(from_email=settings.EMAIL_FROM,to_emails=recipient,subject=subject,html_content=body))
    if response.status_code!=202:raise RuntimeError('Email provider did not accept notification')
    return response.headers.get('X-Message-Id','accepted-without-reference')

@atomic_command
def email_result(db,row_id,attempt,reference):
    item=db.query(NotificationOutbox).filter_by(id=row_id).with_for_update().one()
    if item.attempts!=attempt or item.status!='processing':return
    item.status='provider_accepted';item.provider_reference=reference;item.accepted_at=datetime.now(timezone.utc);item.lease_until=None;item.last_error=None


def run_email_once(db):
    claimed=claim(db,NotificationOutbox,queued='queued')
    if not claimed:return False
    row_id,attempt=claimed
    item=db.get(NotificationOutbox,row_id)
    user=db.get(User,item.recipient_id)
    recipient=user.email
    subject='PaySure project notification'
    body=f"<p>{escape(item.payload['kind'])}: {escape(item.payload['title'])}</p><p>Open your PaySure account to review. This message is not a bank settlement confirmation.</p>"
    db.rollback()
    try:
        reference=send_email(recipient,subject,body)
        email_result(db,row_id,attempt,reference)
    except Exception as error:fail(db,NotificationOutbox,row_id,attempt,error,queued='queued')
    return True
