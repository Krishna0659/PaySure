import uuid, json, hmac, hashlib
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models import Invoice, Milestone, Escrow, Payment, PaymentInbox, User, UserRole
from app.core.policy import Actor
from app.core.config import settings
from app.schemas.payment import PaymentOrderCreate, PaymentVerify
from app.services import payment_service as payments
from app.services import payment_inbox as inbox
from app.services.accounting import project_balance
from tests.payment_helpers import signature
from tests.db_support import temporary_database, migrate

@pytest.fixture
def setup_payment(db, client_user, freelancer_user, payment_provider, monkeypatch):
    monkeypatch.setattr(settings,'RAZORPAY_WEBHOOK_SECRET','inbox-test-secret')
    invoice=Invoice(invoice_number=uuid.uuid4().hex,title='Recovery',total_amount=100,currency='INR',status='sent',client_id=client_user.id,freelancer_id=freelancer_user.id,created_by_id=client_user.id)
    db.add(invoice);db.flush()
    db.add(Milestone(invoice_id=invoice.id,title='Work',amount=100,order=1,status='pending'))
    db.commit()
    return invoice.id, Actor(client_user.id)

def make_order(db, setup_payment):
    invoice_id, actor=setup_payment
    return payments.create_payment_order(db,PaymentOrderCreate(invoice_id=invoice_id,amount=100),actor=actor)

def verification(order):
    return PaymentVerify(payment_id=order['payment_id'],razorpay_order_id=order['razorpay_order_id'],razorpay_payment_id='pay_'+order['razorpay_order_id'],razorpay_signature=signature(order['razorpay_order_id']))

def event(order, kind='payment.captured'):
    raw=json.dumps({'event':kind,'payload':{'payment':{'entity':{'id':'pay_'+order['razorpay_order_id'],'order_id':order['razorpay_order_id'],'amount':10000,'currency':'INR','status':'captured','captured':True}}}}).encode()
    return raw,hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode(),raw,hashlib.sha256).hexdigest()

def test_provider_calls_have_no_open_transaction(db,setup_payment,payment_provider,monkeypatch):
    original=payment_provider.order.create
    def create(payload):
        assert not db.in_transaction()
        # New connection cannot see savepoint-owned test fixtures; durable commit is
        # separately exercised in the concurrent real-transaction test below.
        return original(payload)
    monkeypatch.setattr(payment_provider.order,'create',create)
    order=make_order(db,setup_payment)
    fetch=payment_provider.payment.fetch
    def get(payment_id):
        assert not db.in_transaction()
        return fetch(payment_id)
    monkeypatch.setattr(payment_provider.payment,'fetch',get)
    payments.verify_payment(db,verification(order),actor=setup_payment[1])
    assert project_balance(db,setup_payment[0])==10000

def test_lost_order_response_is_reconciled_not_recreated(db,setup_payment,payment_provider,monkeypatch):
    original=payment_provider.order.create
    saved=[]
    def timeout(payload):
        saved.append(original(payload))
        raise TimeoutError('response lost')
    monkeypatch.setattr(payment_provider.order,'create',timeout)
    with pytest.raises(HTTPException) as exc: make_order(db,setup_payment)
    assert exc.value.status_code==503
    assert db.query(Payment).one().attempt_state=='unknown'
    with pytest.raises(HTTPException) as exc: make_order(db,setup_payment)
    assert exc.value.status_code==409 and len(saved)==1
    monkeypatch.setattr(payment_provider.order,'all',lambda params:{'items':saved},raising=False)
    result=payments.reconcile_order(db,db.query(Payment).one().id,actor=setup_payment[1])
    assert result['razorpay_order_id']==saved[0]['id']
    assert make_order(db,setup_payment)['payment_id']==result['payment_id']

def test_durable_inbox_duplicate_conflict_and_worker_restart(db,setup_payment):
    order=make_order(db,setup_payment)
    raw,sig=event(order)
    first=inbox.accept_event(db,raw,sig,'evt-one')
    assert inbox.accept_event(db,raw,sig,'evt-one')==first
    raw2,sig2=event(order,'payment.failed')
    with pytest.raises(HTTPException): inbox.accept_event(db,raw2,sig2,'evt-one')
    claim=inbox.claim_event(db)
    item=db.get(PaymentInbox,claim[0]);item.lease_until=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
    assert inbox.run_once(db)
    assert db.get(PaymentInbox,claim[0]).status=='done'
    inbox.process_event(db,*claim) # stale worker cannot act
    assert project_balance(db,setup_payment[0])==10000
    # Different event ID describes same capture; business key prevents second credit.
    inbox.accept_event(db,raw,sig,'evt-two');inbox.run_once(db)
    payments.verify_payment(db,verification(order),actor=setup_payment[1])
    assert project_balance(db,setup_payment[0])==10000

def test_missing_order_event_is_retained_for_retry(db,setup_payment):
    raw,sig=event({'razorpay_order_id':'order_not_yet_visible'})
    inbox.accept_event(db,raw,sig,'early-event')
    inbox.run_once(db)
    item=db.query(PaymentInbox).one()
    assert item.status=='pending' and item.attempts==1 and item.last_error

@pytest.mark.parametrize('delay',[0,.005,.02,.05])
def test_callback_webhook_race_one_credit(delay,payment_provider,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    import time
    monkeypatch.setattr(settings,'RAZORPAY_WEBHOOK_SECRET','inbox-test-secret')
    with temporary_database() as (url,engine):
        migrate(url)
        with Session(engine) as db:
            users=[]
            for role in [UserRole.client,UserRole.freelancer]:
                user=User(clerk_id='fixture_'+role.value,email=role.value+'@example.invalid',full_name='Fixture',role=role,is_active=True,is_onboarded=True,is_verified=True)
                db.add(user);db.flush();users.append(user.id)
            inv=Invoice(invoice_number='RACE',title='Race',total_amount=100,currency='INR',status='sent',client_id=users[0],freelancer_id=users[1],created_by_id=users[0]);db.add(inv);db.flush()
            inv_id=inv.id;actor=Actor(users[0]);db.add(Milestone(invoice_id=inv.id,title='Work',amount=100,order=1,status='pending'));db.commit()
            order=make_order(db,(inv_id,actor));raw,sig=event(order);inbox.accept_event(db,raw,sig,'race')
        barrier=Barrier(2)
        def call(n):
            with Session(engine) as db:
                barrier.wait();time.sleep(n*delay)
                if n: return inbox.run_once(db)
                return payments.verify_payment(db,verification(order),actor=actor).status
        with ThreadPoolExecutor(2) as pool: results=list(pool.map(call,[0,1]))
        with Session(engine) as db:
            assert project_balance(db,inv_id)==10000
            assert db.query(PaymentInbox).one().status=='done'
            assert db.query(Payment).one().status=='captured'
