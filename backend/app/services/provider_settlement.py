import hashlib,json,uuid
from datetime import datetime,timezone,timedelta
from fastapi import HTTPException
from sqlalchemy import func
from app.models import Beneficiary, SettlementIntent, ReconciliationIssue, RiskHold, Payment, Escrow, JournalPosting, JournalOperation, User, SecurityEvent
from app.core.policy import actor_user,invoice_for,atomic_command,has_open_dispute
from app.core.security import require_recent_mfa
from app.core.config import settings
from app.core.money import require_money_enabled
from app.services.accounting import post,balance
from app.services.provider_adapter import RazorpayRoute,require_settlement


def adapter():return RazorpayRoute()


def require_not_held(db,user_id):
    if db.query(RiskHold.id).filter_by(user_id=user_id).first():raise HTTPException(409,'Account is held for risk review')


def register_beneficiary(db,reference,*,actor):
    user=actor_user(db,actor,write=True)
    require_recent_mfa(dict(actor.claims or {}),user)
    if user.role!='freelancer':raise HTTPException(403,'Freelancer beneficiary required')
    require_settlement(db)
    user_id=user.id;db.rollback()
    evidence=adapter().beneficiary(reference)
    if evidence.get('id')!=reference or evidence.get('reference_id')!=str(user_id) or evidence.get('status')!='activated':
        raise HTTPException(409,'Partner-verified beneficiary binding is not established')
    return _store_beneficiary(db,reference,actor)

@atomic_command
def _store_beneficiary(db,reference,actor):
    user=actor_user(db,actor,write=True);require_recent_mfa(dict(actor.claims or {}),user)
    db.query(User).filter_by(id=user.id).with_for_update().one()
    require_not_held(db,user.id)
    if db.query(SettlementIntent.id).filter(SettlementIntent.user_id==user.id,SettlementIntent.status.in_(['reserved','sending','pending','unknown'])).first():
        raise HTTPException(409,'Resolve pending operations before changing beneficiary')
    record=db.get(Beneficiary,user.id)
    if record and record.account_reference==reference and record.status=='verified':return record
    if not record:
        record=Beneficiary(user_id=user.id);db.add(record)
    record.account_reference=reference;record.provider_scope=settings.RAZORPAY_KEY_ID;record.status='verified'
    record.verified_at=datetime.now(timezone.utc);record.hold_until=record.verified_at+timedelta(hours=settings.BENEFICIARY_HOLD_HOURS)
    db.add(SecurityEvent(action='beneficiary.change',actor=str(user.id),target_id=str(user.id),reason='Partner verified reference changed; cooling-off hold applied'))
    return record

@atomic_command
def reserve(db,invoice_id,kind,amount,key,*,actor):
    require_settlement(db)
    if kind not in ('transfer','refund') or type(amount) is not int or not 0<amount<=settings.MAX_TRANSFER_PAISE:
        raise HTTPException(400,'Invalid settlement kind or integer paise limit')
    if not key or len(key)>100:raise HTTPException(400,'Bounded idempotency key required')
    invoice=invoice_for(db,invoice_id,actor,'freelancer' if kind=='transfer' else 'client',lock=True)
    user=actor_user(db,actor,write=True)
    require_recent_mfa(dict(actor.claims or {}),user)
    # Serialize a user's limits and beneficiary changes across different projects.
    db.query(User).filter_by(id=user.id).with_for_update().one()
    require_not_held(db,user.id)
    if has_open_dispute(db,invoice.id):raise HTTPException(409,'Contested project settlement is held')
    fingerprint=hashlib.sha256(json.dumps([str(invoice.id),kind,amount]).encode()).hexdigest()
    operation_key=f'{kind}:{user.id}:{key}'
    existing=db.query(SettlementIntent).filter_by(operation_key=operation_key).first()
    if existing:
        if existing.fingerprint!=fingerprint:raise HTTPException(409,'Settlement key conflicts')
        return existing
    payment=db.query(Payment).join(Escrow).filter(Escrow.invoice_id==invoice.id,Payment.status=='captured',Payment.provider_scope==settings.RAZORPAY_KEY_ID).one_or_none()
    if not payment:raise HTTPException(409,'Verified original payment source required')
    beneficiary=None
    if kind=='transfer':
        beneficiary=db.get(Beneficiary,user.id)
        if not beneficiary or beneficiary.status!='verified' or beneficiary.provider_scope!=settings.RAZORPAY_KEY_ID or beneficiary.hold_until>datetime.now(timezone.utc):
            raise HTTPException(409,'Beneficiary verification/cooling-off hold incomplete')
        used=db.query(func.coalesce(func.sum(SettlementIntent.amount_paise),0)).filter(SettlementIntent.user_id==user.id,SettlementIntent.kind=='transfer',SettlementIntent.status.notin_(['failed','reversed']),SettlementIntent.created_at>=datetime.now(timezone.utc)-timedelta(days=1)).scalar()
        if used+amount>settings.DAILY_TRANSFER_PAISE:raise HTTPException(409,'Daily transfer limit exceeded')
    source=f'entitlement:{user.id}' if kind=='transfer' else f'refund:{invoice.id}'
    # Per-project earned amounts cannot be spent against another project's source.
    net=db.query(func.coalesce(func.sum(JournalPosting.amount_paise),0)).join(JournalOperation).filter(JournalOperation.reference==str(invoice.id),JournalPosting.account_key==source).scalar()
    if net<amount:raise HTTPException(409,'Insufficient remaining entitlement for this source payment')
    item=SettlementIntent(invoice_id=invoice.id,payment_id=payment.id,user_id=user.id,kind=kind,amount_paise=amount,operation_key=operation_key,fingerprint=fingerprint,provider_scope=settings.RAZORPAY_KEY_ID,beneficiary_reference=beneficiary.account_reference if beneficiary else None)
    db.add(item);db.flush()
    post(db,f'reserve:{item.id}',str(invoice.id),[(source,source.split(':')[0],-amount),(f'reservation:{item.id}','reservation',amount)])
    return item


def scoped_payment(db, item):
    payment = db.get(Payment, item.payment_id)
    if (not settings.RAZORPAY_KEY_ID or item.provider_scope != settings.RAZORPAY_KEY_ID
            or not payment or payment.provider_scope != item.provider_scope):
        raise HTTPException(409, 'Settlement provider scope mismatch')
    return payment


def request_view(item,payment):
    return {'id':str(item.id),'kind':item.kind,'amount':item.amount_paise,'payment':payment.razorpay_payment_id,'beneficiary':item.beneficiary_reference,'reference':item.provider_reference}

@atomic_command
def prepare_dispatch(db,intent_id):
    item=db.get(SettlementIntent,intent_id)
    if not item:raise HTTPException(404,'Settlement intent not found')
    from app.models import Invoice
    invoice=db.query(Invoice).filter_by(id=item.invoice_id).with_for_update().one()
    db.refresh(item)
    if item.status!='reserved':return None
    require_settlement(db);require_not_held(db,item.user_id)
    if has_open_dispute(db,invoice.id):raise HTTPException(409,'Settlement frozen')
    user=db.get(User,item.user_id,populate_existing=True)
    if not user.is_active:raise HTTPException(409,'Account disabled')
    item.status='sending';item.updated_at=datetime.now(timezone.utc)
    return request_view(item,scoped_payment(db,item))

@atomic_command
def unknown(db,intent_id,error):
    item=db.query(SettlementIntent).filter_by(id=intent_id).with_for_update().one()
    if item.status=='sending':item.status='unknown';item.last_error=type(error).__name__;item.updated_at=datetime.now(timezone.utc)


def dispatch(db,intent_id):
    request=prepare_dispatch(db,intent_id)
    if request is None:return
    send_prepared(db, intent_id, request)


def send_prepared(db, intent_id, request):
    try:evidence=adapter().create(request)
    except Exception as error:
        unknown(db,intent_id,error);return
    try:apply_evidence(db,intent_id,evidence)
    except Exception as error:
        unknown(db,intent_id,error)

@atomic_command
def apply_evidence(db,intent_id,evidence):
    item=db.get(SettlementIntent,intent_id)
    from app.models import Invoice
    invoice=db.query(Invoice).filter_by(id=item.invoice_id).with_for_update().one()
    db.refresh(item)
    payment=scoped_payment(db,item)
    source_field='payment_id' if item.kind=='refund' else 'source'
    if evidence.get(source_field)!=payment.razorpay_payment_id or type(evidence.get('amount')) is not int or evidence['amount']!=item.amount_paise or evidence.get('currency')!='INR' or not isinstance(evidence.get('id'),str):
        raise HTTPException(409,'Provider settlement terms mismatch')
    if not evidence['id'].strip() or (item.provider_reference and item.provider_reference!=evidence['id']):raise HTTPException(409,'Provider reference mismatch')
    if item.kind=='transfer' and evidence.get('recipient')!=item.beneficiary_reference:raise HTTPException(409,'Transfer beneficiary mismatch')
    # Unsolicited evidence cannot consume an undispatched reservation.
    if item.status=='reserved':raise HTTPException(409,'Intent was not dispatched')
    item.provider_reference=evidence['id'];item.updated_at=datetime.now(timezone.utc)
    source=f'entitlement:{item.user_id}' if item.kind=='transfer' else f'refund:{invoice.id}'
    state=evidence.get('status')
    if state in ('processed','reversed','partially_reversed'):
        if item.status=='failed':raise HTTPException(409,'Conflicting success after terminal failure; investigate')
        post(db,f'provider-complete:{item.id}',str(invoice.id),[(f'reservation:{item.id}','reservation',-item.amount_paise),('clearing:razorpay','clearing',item.amount_paise)])
        item.status='succeeded'
        reversed_amount=evidence.get('amount_reversed',0)
        if type(reversed_amount) is not int or not item.reversal_paise<=reversed_amount<=item.amount_paise:raise HTTPException(409,'Invalid reversal evidence')
        if ((state == 'reversed' and reversed_amount != item.amount_paise)
                or (state == 'partially_reversed' and not 0 < reversed_amount < item.amount_paise)):
            raise HTTPException(409, 'Reversal status conflicts with amount')
        if reversed_amount>item.reversal_paise:
            delta=reversed_amount-item.reversal_paise
            post(db,f'provider-reversal:{item.id}:{reversed_amount}',str(invoice.id),[('clearing:razorpay','clearing',-delta),(source,source.split(':')[0],delta)])
            item.reversal_paise=reversed_amount
        if item.reversal_paise:item.status='reversed' if item.reversal_paise==item.amount_paise else 'partially_reversed'
        # A processed transfer is NOT proof the beneficiary bank has credited funds.
        item.bank_status='processed_bank_unverified'
    elif state=='failed':
        if item.status in ('succeeded','reversed','partially_reversed'):raise HTTPException(409,'Late failure conflicts with completed settlement')
        post(db,f'provider-failed:{item.id}',str(invoice.id),[(f'reservation:{item.id}','reservation',-item.amount_paise),(source,source.split(':')[0],item.amount_paise)])
        item.status='failed'
    else:
        if item.status not in ('succeeded','failed','reversed','partially_reversed'):item.status='pending'
    return item


def reconcile_intent(db,intent_id):
    item=db.get(SettlementIntent,intent_id)
    request=request_view(item,scoped_payment(db,item));db.rollback()
    evidence=adapter().reconcile(request)
    return apply_evidence(db,intent_id,evidence)

@atomic_command
def flag_issue(db,key,reference,category,detail):
    item=db.query(ReconciliationIssue).filter_by(operation_key=key).first()
    if not item:
        item=ReconciliationIssue(operation_key=key,reference=reference,category=category,detail=detail);db.add(item)
    return item


def scoped_ids(db, model, predicate, stop=None):
    # Seek on the PK. Release each page before any provider request.
    # New UUIDs behind the cursor are eligible on the next sweep.
    last = None
    while stop is None or not stop.is_set():
        query = db.query(model.id).filter(
            model.provider_scope == settings.RAZORPAY_KEY_ID, predicate)
        if last is not None:
            query = query.filter(model.id > last)
        page = [row.id for row in query.order_by(model.id).limit(128).all()]
        db.rollback()
        for key in page:
            if stop is not None and stop.is_set():
                return
            yield key
        if len(page) < 128:
            return
        last = page[-1]


def reconcile_all(db, stop=None):
    count = 0
    active = SettlementIntent.status.in_(
        ['sending','unknown','pending','succeeded','partially_reversed'])
    for intent_id in scoped_ids(db, SettlementIntent, active, stop):
        count += 1
        try:reconcile_intent(db,intent_id)
        except Exception as error:
            db.rollback();flag_issue(db,f'settlement:{intent_id}',str(intent_id),'provider_difference',type(error).__name__)
    return count


def reconcile_payments(db, stop=None):
    count = 0
    from app.services.payment_service import get_razorpay_client, validate_capture
    provider=get_razorpay_client(read_only=True)
    for payment_id in scoped_ids(db, Payment, Payment.status == 'captured', stop):
        count += 1
        payment=db.get(Payment,payment_id, populate_existing=True)
        if not payment or payment.provider_scope != settings.RAZORPAY_KEY_ID or payment.status != 'captured':
            db.rollback()
            continue
        reference=payment.razorpay_payment_id
        expected_refund=db.query(func.coalesce(func.sum(SettlementIntent.amount_paise),0)).filter(SettlementIntent.payment_id==payment_id,SettlementIntent.kind=='refund',SettlementIntent.status=='succeeded').scalar()
        capture_key=f'capture:{payment.provider_scope}:{reference}'
        recorded=db.query(JournalOperation.id).filter_by(operation_key=capture_key).first() is not None
        # Copy expected evidence before releasing the transaction.
        expected=type('ExpectedPayment',(),dict(razorpay_order_id=payment.razorpay_order_id,amount=payment.amount,currency=payment.currency,notes=payment.notes))()
        db.rollback()
        try:
            evidence=provider.payment.fetch(reference)
            validate_capture(expected,evidence)
            if not recorded or evidence.get('amount_refunded',0)!=expected_refund:
                raise ValueError('Capture journal or refund total differs')
            if evidence.get('fee',0) or evidence.get('tax',0):
                flag_issue(db,f'fees:{payment_id}',str(payment_id),'unapproved_provider_fees','Provider fees/tax require approved accounting treatment')
        except Exception as error:
            db.rollback();flag_issue(db,f'payment:{payment_id}',str(payment_id),'payment_difference',type(error).__name__)
    return count

@atomic_command
def chargeback(db,verified):
    from app.services.webhook_service import VerifiedWebhook
    if not isinstance(verified,VerifiedWebhook):raise HTTPException(403,'Signed provider evidence required')
    payload=verified.payload
    if payload.get('event') not in ('payment.dispute.created','payment.dispute.lost'):raise HTTPException(400,'Unsupported chargeback event')
    entity=payload.get('payload',{}).get('dispute',{}).get('entity',{})
    payment=db.query(Payment).filter_by(razorpay_payment_id=entity.get('payment_id'),provider_scope=settings.RAZORPAY_KEY_ID).one_or_none()
    if not payment:raise HTTPException(409,'Chargeback payment is not yet reconciled')
    from app.models import Invoice
    from app.core.amounts import paise
    invoice=db.query(Invoice).filter_by(id=payment.escrow.invoice_id).with_for_update().one()
    amount=entity.get('amount');reference=entity.get('id')
    if not reference or type(amount) is not int or not 0<amount<=paise(payment.amount):raise HTTPException(400,'Invalid chargeback evidence')
    for user_id in (invoice.client_id,invoice.freelancer_id):
        key=f'chargeback:{reference}:{user_id}'
        if user_id and not db.query(RiskHold.id).filter_by(operation_key=key).first():
            db.add(RiskHold(user_id=user_id,reason='Provider dispute requires risk review',operation_key=key))
    if payload['event']=='payment.dispute.lost' and settings.CHARGEBACK_LOSS_POLICY_APPROVED:
        post(db,f'chargeback-loss:{reference}',str(invoice.id),[('loss:chargeback','loss',-amount),('clearing:razorpay','clearing',amount)])
    else:
        flag_issue(db,f'chargeback:{reference}',str(invoice.id),'chargeback','Partner dispute/reserve policy review required; beneficiary funds are held')
    return {'status':'ok'}


def dispatch_once(db):
    # Discovery is advisory. prepare_dispatch locks invoice and refreshes
    # the intent before committing sending. Never replay a sending intent.
    candidates = db.query(SettlementIntent.id).filter_by(
        status='reserved', provider_scope=settings.RAZORPAY_KEY_ID
    ).order_by(SettlementIntent.created_at, SettlementIntent.id).limit(16).all()
    db.rollback()
    for (intent_id,) in candidates:
        try:
            request = prepare_dispatch(db, intent_id)
        except HTTPException as exc:
            db.rollback()
            if exc.status_code == 503:
                return False
            continue
        if request is not None:
            send_prepared(db, intent_id, request)
            return True
    return False
