import time, uuid
from datetime import datetime, timezone, timedelta
import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from app.models import Invoice, Milestone, Dispute, SettlementDecision, ProjectEvent
from app.core.policy import Actor
from app.core.config import settings
from app.schemas.dispute import DisputeCreate, DisputeResolve
from app.services import dispute_service as disputes, milestone_service as work, settlement_service as settlement
from app.services.accounting import project_balance, balance
from app.services.escrow_service import release_milestone_payment
from tests.test_milestone5_payments import setup_payment, make_order, verification
from app.services.payment_service import verify_payment

@pytest.fixture
def funded(db,setup_payment,freelancer_user,admin_user):
    invoice_id,client=setup_payment
    milestone=db.query(Milestone).filter_by(invoice_id=invoice_id).one()
    milestone.amount=40
    second=Milestone(invoice_id=invoice_id,title='Remaining',amount=60,order=2,status='pending')
    db.add(second);db.commit()
    order=make_order(db,setup_payment)
    verify_payment(db,verification(order),actor=client)
    admin=Actor(admin_user.id,{'sub':admin_user.clerk_id,'v':2,'iat':int(time.time()),'fva':[0,0]})
    return invoice_id,milestone.id,second.id,client,Actor(freelancer_user.id),admin

def open_case(db,funded):
    invoice_id,first,second,client,freelancer,admin=funded
    work.submit_milestone(db,first,actor=freelancer,notes='Evidence')
    return disputes.raise_dispute(db,DisputeCreate(milestone_id=first,reason='Review'),actor=client)

def mature(db,case):
    case.evidence_deadline=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()

def test_partial_refund_leaves_remaining_work_and_immutable_decision(db,funded):
    invoice_id,first,second,client,freelancer,admin=funded
    case=open_case(db,funded)
    disputes.case_evidence(db,case.id,'Client evidence',actor=client)
    disputes.case_evidence(db,case.id,'Freelancer evidence',actor=freelancer)
    disputes.review_dispute(db,case.id,actor=admin)
    with pytest.raises(HTTPException): disputes.resolve_dispute(db,case.id,DisputeResolve(status='resolved_refund'),actor=admin)
    mature(db,case)
    disputes.resolve_dispute(db,case.id,DisputeResolve(status='resolved_refund',admin_notes='Refund first allocation'),actor=admin)
    assert project_balance(db,invoice_id)==6000 and balance(db,f'refund:{invoice_id}')==4000
    assert db.get(Milestone,second).status=='in_progress'
    assert db.get(Invoice,invoice_id).status=='in_progress'
    with pytest.raises(HTTPException): disputes.review_dispute(db,case.id,actor=admin)
    with pytest.raises(HTTPException): disputes.resolve_dispute(db,case.id,DisputeResolve(status='resolved_refund'),actor=admin)
    disputes.appeal_case(db,case.id,'Please review decision',actor=freelancer)
    assert project_balance(db,invoice_id)==6000
    with pytest.raises(DBAPIError): db.execute(text("UPDATE settlement_decisions SET refund_paise=1"))
    db.rollback()
    work.submit_milestone(db,second,actor=freelancer);work.approve_milestone(db,second,actor=client)
    release_milestone_payment(db,second,actor=client)
    assert project_balance(db,invoice_id)==0 and db.get(Invoice,invoice_id).status=='completed'
    assert db.get(Invoice,invoice_id).escrow.status=='settled'

def test_split_award_and_frozen_release(db,funded):
    invoice_id,first,second,client,freelancer,admin=funded
    case=open_case(db,funded)
    with pytest.raises(HTTPException): release_milestone_payment(db,first,actor=client)
    disputes.review_dispute(db,case.id,actor=admin);mature(db,case)
    disputes.resolve_dispute(db,case.id,DisputeResolve(status='resolved',release_paise=1500,refund_paise=2500,admin_notes='Split'),actor=admin)
    assert balance(db,f'entitlement:{freelancer.user_id}')==1500
    assert balance(db,f'refund:{invoice_id}')==2500
    assert project_balance(db,invoice_id)==6000
    assert db.get(Milestone,first).status=='settled'

def test_submitted_work_requires_other_party_exit_acceptance(db,funded):
    invoice_id,first,second,client,freelancer,admin=funded
    work.submit_milestone(db,first,actor=freelancer)
    proposal=settlement.request_exit(db,invoice_id,{str(first):2000,str(second):0},actor=client)
    with pytest.raises(HTTPException): settlement.accept_exit(db,proposal.id,actor=client)
    assert project_balance(db,invoice_id)==10000
    settlement.accept_exit(db,proposal.id,actor=freelancer)
    assert project_balance(db,invoice_id)==0
    assert balance(db,f'entitlement:{freelancer.user_id}')==2000
    assert balance(db,f'refund:{invoice_id}')==8000
    with pytest.raises(HTTPException): settlement.accept_exit(db,proposal.id,actor=freelancer)

def test_revision_history_limit_and_stale_exit(db,funded,monkeypatch):
    invoice_id,first,second,client,freelancer,admin=funded
    monkeypatch.setattr(settings,'REVISION_LIMIT',1)
    work.submit_milestone(db,first,actor=freelancer,notes='Version 1')
    proposal=settlement.request_exit(db,invoice_id,{str(first):0,str(second):0},actor=client)
    work.reject_milestone(db,first,actor=client,feedback='Change requested')
    work.submit_milestone(db,first,actor=freelancer,notes='Version 2')
    with pytest.raises(HTTPException): work.reject_milestone(db,first,actor=client)
    with pytest.raises(HTTPException): settlement.accept_exit(db,proposal.id,actor=freelancer)
    events=db.query(ProjectEvent).filter_by(milestone_id=first,kind='submission').order_by(ProjectEvent.created_at).all()
    assert [e.payload['version'] for e in events]==[1,2]
    assert events[0].payload['notes']=='Version 1'

@pytest.mark.parametrize('with_milestones',[False,True])
def test_cancel_unassigned_refunds_actual_verified_funds(db,setup_payment,with_milestones):
    invoice_id,client=setup_payment
    invoice=db.get(Invoice,invoice_id);invoice.freelancer_id=None;db.commit()
    order=make_order(db,setup_payment);verify_payment(db,verification(order),actor=client)
    if not with_milestones:
        # Representative reconciled legacy project without allocations.
        db.query(Milestone).filter_by(invoice_id=invoice_id).delete();db.commit()
    settlement.cancel_unassigned(db,invoice_id,actor=client)
    assert project_balance(db,invoice_id)==0
    assert balance(db,f'refund:{invoice_id}')==10000
    assert db.get(Invoice,invoice_id).status=='cancelled'
