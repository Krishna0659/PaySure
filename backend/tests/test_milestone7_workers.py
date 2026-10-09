from datetime import datetime, timezone, timedelta
import pytest
from app.models import DurableJob, NotificationOutbox, Milestone, AgreementPolicy, JournalOperation
from app.core.config import settings
from app.services import durable_work as jobs, milestone_service as work, dispute_service as disputes
from app.services.accounting import project_balance
from app.schemas.dispute import DisputeCreate
from tests.test_milestone6_settlements import funded
from tests.test_milestone5_payments import setup_payment


def submit_with_policy(db,funded):
    invoice_id,first,second,client,freelancer,admin=funded
    jobs.accept_policy(db,invoice_id,jobs.POLICY_VERSION,actor=client)
    jobs.accept_policy(db,invoice_id,jobs.POLICY_VERSION,actor=freelancer)
    work.submit_milestone(db,first,actor=freelancer,notes='Version 1')
    return db.query(DurableJob).filter_by(kind='auto_approval').one()


def make_due(db,job,client):
    import uuid
    notification=jobs.acknowledge(db,uuid.UUID(job.payload['notification_id']),actor=client)
    notification.read_at=datetime.now(timezone.utc)-timedelta(hours=25)
    job.available_at=datetime.now(timezone.utc)-timedelta(seconds=1)
    db.commit()

def test_no_policy_never_auto_releases(db,funded):
    invoice_id,first,second,client,freelancer,admin=funded
    work.submit_milestone(db,first,actor=freelancer)
    assert db.query(DurableJob).filter_by(kind='auto_approval').count()==0
    assert project_balance(db,invoice_id)==10000

def test_notification_read_starts_contract_deadline(db,funded):
    job=submit_with_policy(db,funded)
    assert job.status=='held'
    assert jobs.claim(db,DurableJob) is None
    import uuid
    notification=jobs.acknowledge(db,uuid.UUID(job.payload['notification_id']),actor=funded[3])
    db.refresh(job)
    assert job.status=='pending'
    assert job.available_at==notification.read_at+timedelta(hours=24)
    assert jobs.claim(db,DurableJob) is None

def test_release_failure_rolls_back_approval_and_recovers_once(db,funded,monkeypatch):
    job=submit_with_policy(db,funded);make_due(db,job,funded[3])
    monkeypatch.setattr(settings,'LIVE_MONEY_ENABLED',False)
    assert jobs.run_job_once(db)
    db.refresh(job)
    assert job.status=='pending' and job.last_error
    assert db.get(Milestone,funded[1]).status=='submitted'
    monkeypatch.setattr(settings,'LIVE_MONEY_ENABLED',True)
    job.available_at=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
    assert jobs.run_job_once(db)
    assert project_balance(db,funded[0])==6000
    assert db.get(Milestone,funded[1]).status=='released'
    db.refresh(job);assert job.status=='done'
    jobs.execute_job(db,job.id,job.attempts)
    assert db.query(JournalOperation).filter_by(operation_key=f'release:{funded[1]}').count()==1

def test_stale_submission_job_and_dispute_hold(db,funded):
    job=submit_with_policy(db,funded);make_due(db,job,funded[3])
    work.reject_milestone(db,funded[1],actor=funded[3],feedback='Revise')
    work.submit_milestone(db,funded[1],actor=funded[4],notes='Version 2')
    jobs.run_job_once(db);db.refresh(job)
    assert job.status=='obsolete'
    new=db.query(DurableJob).filter(DurableJob.kind=='auto_approval',DurableJob.id!=job.id).one()
    make_due(db,new,funded[3])
    disputes.raise_dispute(db,DisputeCreate(milestone_id=funded[1],reason='Review'),actor=funded[3])
    assert jobs.run_job_once(db)
    assert project_balance(db,funded[0])==10000
    db.refresh(new);assert new.status=='pending' and new.last_error

def test_lease_expiry_and_old_worker_fencing(db,funded):
    job=submit_with_policy(db,funded);make_due(db,job,funded[3])
    old=jobs.claim(db,DurableJob)
    db.refresh(job);job.lease_until=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
    new=jobs.claim(db,DurableJob)
    assert new[0]==old[0] and new[1]==old[1]+1
    jobs.execute_job(db,*old)
    assert project_balance(db,funded[0])==10000
    jobs.execute_job(db,*new)
    assert project_balance(db,funded[0])==6000

def test_email_failure_visible_and_html_escaped(db,funded,monkeypatch):
    first=db.query(NotificationOutbox).first()
    first.payload={**first.payload,'title':'<img src=x onerror=attack>'};db.commit()
    def broken(*args):raise TimeoutError('sensitive provider data must not be stored')
    monkeypatch.setattr(jobs,'send_email',broken)
    jobs.run_email_once(db)
    failed=db.query(NotificationOutbox).filter(NotificationOutbox.last_error.is_not(None)).one()
    assert failed.status=='queued' and failed.last_error=='TimeoutError'
    failed.payload={**failed.payload,'title':'<img src=x onerror=attack>'}
    failed.available_at=datetime.now(timezone.utc)-timedelta(days=1);db.commit()
    captured=[]
    def accepted(recipient,subject,body):
        assert not db.in_transaction()
        captured.append(body)
        return 'provider-test-reference'
    monkeypatch.setattr(jobs,'send_email',accepted)
    jobs.run_email_once(db)
    db.refresh(failed)
    assert failed.status=='provider_accepted' and failed.read_at is None
    assert '<img' not in captured[0] and '&lt;img' in captured[0]
