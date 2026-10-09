"""One atomic signed-paise journal. Call only inside authorized business commands."""
import hashlib
import json
from sqlalchemy import text, func
from sqlalchemy.dialects.postgresql import insert
from fastapi import HTTPException
from app.models.journal import JournalAccount, JournalOperation, JournalPosting


def balance(db, account):
    return int(db.query(func.coalesce(func.sum(JournalPosting.amount_paise), 0)).filter(JournalPosting.account_key == account).scalar())


def post(db, key, reference, postings):
    if not db.info.get('project_command_depth'):
        raise RuntimeError('Journal requires an authorized atomic command')
    postings = sorted(postings)  # (account key, kind, signed paise)
    if len(postings) < 2 or sum(p[2] for p in postings) != 0:
        raise ValueError('Journal must balance')
    if len({p[0] for p in postings}) != len(postings):
        raise ValueError('Consolidate duplicate accounts')
    if any(type(p[2]) is not int or p[2] == 0 or abs(p[2]) > 100_000_000 for p in postings):
        raise ValueError('Invalid integer paise posting')
    fingerprint = hashlib.sha256(json.dumps([reference, postings], separators=(',', ':')).encode()).hexdigest()
    # Serialize the operation key, then accounts in one globally stable order.
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))'), {'key': 'operation:' + key})
    existing = db.query(JournalOperation).filter_by(operation_key=key).first()
    if existing:
        if existing.fingerprint != fingerprint:
            raise HTTPException(409, 'Idempotency key reused with different terms')
        return existing
    for account, kind, _ in postings:
        db.execute(insert(JournalAccount).values(key=account, kind=kind).on_conflict_do_nothing(index_elements=['key']))
        record = db.query(JournalAccount).filter_by(key=account).with_for_update().one()
        if record.kind != kind:
            raise HTTPException(409, 'Accounting account classification conflict')
    for account, kind, amount in postings:
        if kind not in ('clearing', 'loss') and balance(db, account) + amount < 0:
            raise HTTPException(409, 'Insufficient verified funds; legacy balances require reconciliation')
    operation = JournalOperation(operation_key=key, fingerprint=fingerprint, reference=reference)
    db.add(operation)
    db.flush()
    for account, _, amount in postings:
        db.add(JournalPosting(operation_id=operation.id, account_key=account, amount_paise=amount))
    db.flush()
    # Validate now as well as at commit, including tests running inside savepoints.
    db.execute(text('SET CONSTRAINTS journal_balanced IMMEDIATE'))
    db.execute(text('SET CONSTRAINTS journal_balanced DEFERRED'))
    return operation


def project_balance(db, invoice_id):
    return balance(db, f'escrow:{invoice_id}')
