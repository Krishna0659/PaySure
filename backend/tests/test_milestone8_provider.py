import time,uuid
from datetime import datetime,timezone,timedelta
import pytest
from fastapi import HTTPException
from app.core.policy import Actor
from app.core.config import settings
from app.models import User,SettlementIntent,ReconciliationIssue,Beneficiary,RiskHold
from app.services import provider_settlement as provider, milestone_service as work, settlement_service as settlement
from app.services.escrow_service import release_milestone_payment
from app.services.accounting import balance,project_balance
from tests.test_milestone6_settlements import funded
from tests.test_milestone5_payments import setup_payment

@pytest.fixture
def route(db,funded,monkeypatch):
    monkeypatch.setattr(settings,'ROUTE_SETTLEMENT_APPROVED',True)
    monkeypatch.setattr(settings,'ROUTE_APPROVAL_REF','TEST INFRASTRUCTURE ONLY')
    monkeypatch.setattr(settings,'BENEFICIARY_HOLD_HOURS',0)
    user=db.get(User,funded[4].user_id)
    actor=Actor(user.id,{'sub':user.clerk_id,'v':2,'iat':int(time.time()),'fva':[0,0]})
    class TestRoute:
        calls=0
        timeout=False
        fail=False
        rows={}
        def beneficiary(self,reference):
            assert not db.in_transaction()
            return {'id':reference,'reference_id':str(actor.user_id),'status':'activated'}
        def create(self,request):
            assert not db.in_transaction()
            self.calls+=1
            row={'id':('rfnd_' if request['kind']=='refund' else 'trf_')+request['id'],'amount':request['amount'],'currency':'INR','status':'failed' if self.fail else 'processed','notes':{'paysure_intent':request['id']}}
            row['payment_id' if request['kind']=='refund' else 'source']=request['payment']
            if request['kind']=='transfer':row['recipient']=request['beneficiary']
            self.rows[request['id']]=row
            if self.timeout:raise TimeoutError('response lost')
            return row
        def reconcile(self,request):
            assert not db.in_transaction()
            return self.rows[request['id']]
    adapter=TestRoute();monkeypatch.setattr(provider,'adapter',lambda:adapter)
    provider.register_beneficiary(db,'acc_testverified',actor=actor)
    return actor,adapter


def release_first(db,funded):
    work.submit_milestone(db,funded[1],actor=funded[4]);work.approve_milestone(db,funded[1],actor=funded[3]);release_milestone_payment(db,funded[1],actor=funded[3])

def test_transfer_timeout_keeps_reservation_and_reconciles_once(db,funded,route):
    actor,adapter=route;release_first(db,funded)
    item=provider.reserve(db,funded[0],'transfer',4000,'request-unique',actor=actor);item_id=item.id
    assert provider.reserve(db,funded[0],'transfer',4000,'request-unique',actor=actor).id==item_id
    with pytest.raises(HTTPException):provider.reserve(db,funded[0],'transfer',3900,'request-unique',actor=actor)
    adapter.timeout=True
    provider.dispatch(db,item_id)
    item=db.get(SettlementIntent,item_id);assert item.status=='unknown'
    assert balance(db,f'reservation:{item_id}')==4000 and balance(db,f'entitlement:{actor.user_id}')==0
    provider.dispatch(db,item_id);assert adapter.calls==1
    provider.reconcile_intent(db,item_id)
    provider.reconcile_intent(db,item_id)
    db.refresh(item);assert item.status=='succeeded' and item.bank_status=='processed_bank_unverified'
    assert balance(db,f'reservation:{item_id}')==0 and project_balance(db,funded[0])==6000

def test_confirmed_failure_releases_reservation_and_reversal_compensates(db,funded,route):
    actor,adapter=route;release_first(db,funded)
    first=provider.reserve(db,funded[0],'transfer',2000,'failed-request',actor=actor).id
    adapter.fail=True;provider.dispatch(db,first)
    assert db.get(SettlementIntent,first).status=='failed'
    assert balance(db,f'entitlement:{actor.user_id}')==4000
    adapter.fail=False
    second=provider.reserve(db,funded[0],'transfer',4000,'good-request-1',actor=actor).id
    provider.dispatch(db,second)
    adapter.rows[str(second)]['amount_reversed']=1500
    adapter.rows[str(second)]['status']='partially_reversed'
    provider.reconcile_intent(db,second);provider.reconcile_intent(db,second)
    assert balance(db,f'entitlement:{actor.user_id}')==1500
    adapter.rows[str(second)]['amount_reversed']=4000
    adapter.rows[str(second)]['status']='reversed'
    provider.reconcile_intent(db,second)
    assert balance(db,f'entitlement:{actor.user_id}')==4000
    assert db.get(SettlementIntent,second).status=='reversed'
    from app.services.payment_service import get_wallet_summary
    from app.services.financial_view import released_total
    assert released_total(db,[funded[0]])==4000
    assert get_wallet_summary(db,actor.user_id,actor=actor)['total_released']==40

def test_original_source_partial_refund(db,funded,route):
    actor,adapter=route
    invoice_id,first,second,client,freelancer,admin=funded
    proposal=settlement.request_exit(db,invoice_id,{str(first):0,str(second):0},actor=client)
    settlement.accept_exit(db,proposal.id,actor=freelancer)
    user=db.get(User,client.user_id)
    client=Actor(user.id,{'sub':user.clerk_id,'v':2,'iat':int(time.time()),'fva':[0,0]})
    intent=provider.reserve(db,invoice_id,'refund',4000,'refund-first',actor=client);intent_id=intent.id
    provider.dispatch(db,intent_id)
    assert db.get(SettlementIntent,intent_id).status=='succeeded'
    assert balance(db,f'refund:{invoice_id}')==6000
    assert balance(db,f'reservation:{intent_id}')==0

def test_beneficiary_hold_and_risk_limits(db,funded,route,monkeypatch):
    actor,adapter=route;release_first(db,funded)
    beneficiary=db.get(Beneficiary,actor.user_id);beneficiary.hold_until=datetime.now(timezone.utc)+timedelta(hours=1);db.commit()
    with pytest.raises(HTTPException):provider.reserve(db,funded[0],'transfer',4000,'held-request-1',actor=actor)
    beneficiary.hold_until=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
    monkeypatch.setattr(settings,'DAILY_TRANSFER_PAISE',1000)
    with pytest.raises(HTTPException):provider.reserve(db,funded[0],'transfer',4000,'limit-request-1',actor=actor)
    db.add(RiskHold(user_id=actor.user_id,reason='Investigation',operation_key='test-hold'));db.commit()
    with pytest.raises(HTTPException):provider.reserve(db,funded[0],'transfer',100,'risk-request-1',actor=actor)
    assert balance(db,f'entitlement:{actor.user_id}')==4000

def test_mismatched_provider_evidence_remains_reserved_and_visible(db,funded,route):
    actor,adapter=route;release_first(db,funded)
    intent=provider.reserve(db,funded[0],'transfer',4000,'bad-evidence-1',actor=actor).id
    adapter.timeout=True;provider.dispatch(db,intent)
    adapter.rows[str(intent)]['amount']=1
    provider.reconcile_all(db)
    assert db.query(ReconciliationIssue).filter_by(reference=str(intent)).one().status=='open'
    assert balance(db,f'reservation:{intent}')==4000
