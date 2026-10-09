"""Journal-only read model; old cached balances never authorize spending."""
from sqlalchemy import func
from app.models import Invoice,JournalPosting,JournalOperation,SettlementIntent,LegacyQuarantine
from app.services.accounting import balance,project_balance
from app.core.policy import actor_user,invoice_for


def project_view(db,invoice_id,*,actor):
    invoice=invoice_for(db,invoice_id,actor)
    rows=db.query(JournalPosting.account_key,func.sum(JournalPosting.amount_paise)).join(JournalOperation).filter(JournalOperation.reference==str(invoice.id)).group_by(JournalPosting.account_key).all()
    accounts={key:int(value) for key,value in rows}
    intents=db.query(SettlementIntent).filter_by(invoice_id=invoice.id).all()
    captures=db.query(func.coalesce(func.sum(JournalPosting.amount_paise),0)).join(JournalOperation).filter(JournalOperation.reference==str(invoice.id),JournalOperation.operation_key.like('capture:%'),JournalPosting.account_key==f'escrow:{invoice.id}').scalar()
    return {'currency':'INR','funded_paise':int(captures),'escrow_paise':project_balance(db,invoice.id),
            'earned_available_paise':accounts.get(f'entitlement:{invoice.freelancer_id}',0),
            'refund_entitlement_paise':balance(db,f'refund:{invoice.id}'),
            'reserved_paise':sum(balance(db,f'reservation:{item.id}') for item in intents),
            'provider_processed_paise':sum(item.amount_paise-item.reversal_paise for item in intents if item.status in ('succeeded','partially_reversed')),
            'bank_credit':'UNVERIFIED','settlements':intents,
            'legacy_quarantined':bool(invoice.escrow and db.get(LegacyQuarantine,invoice.escrow.id))}


def user_view(db,*,actor):
    user=actor_user(db,actor)
    projects=db.query(Invoice).filter((Invoice.client_id==user.id)|(Invoice.freelancer_id==user.id)).all()
    items=[{'invoice_id':str(i.id),'title':i.title,**project_view(db,i.id,actor=actor)} for i in projects]
    return {'currency':'INR','earned_available_paise':balance(db,f'entitlement:{user.id}'),
            'escrow_paise':sum(i['escrow_paise'] for i in items),
            'refund_entitlement_paise':sum(i['refund_entitlement_paise'] for i in items if next(p for p in projects if str(p.id)==i['invoice_id']).client_id==user.id),
            'reserved_paise':sum(i['reserved_paise'] for i in items),'bank_credit':'UNVERIFIED','projects':items}


def released_total(db, invoice_ids):
    """Count allocations from escrow, excluding returned provider reservations."""
    from sqlalchemy.orm import aliased
    source=aliased(JournalPosting)
    allocations=db.query(source.operation_id).filter(source.account_key.like('escrow:%'),source.amount_paise<0)
    value=db.query(func.coalesce(func.sum(JournalPosting.amount_paise),0)).join(JournalOperation).filter(
        JournalOperation.reference.in_([str(i) for i in invoice_ids]),
        JournalPosting.account_key.like('entitlement:%'),JournalPosting.amount_paise>0,
        JournalPosting.operation_id.in_(allocations)).scalar()
    return int(value)
