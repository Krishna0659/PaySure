import random
import uuid
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from app.core.amounts import paise
from app.core.policy import atomic_command
from app.services.accounting import post, balance
from app.schemas.invoice import InvoiceCreate
from tests.db_support import temporary_database, migrate

@atomic_command
def book(db, key, amount, source='clearing:test', target='escrow:test'):
    return post(db, key, 'test', [(source, source.split(':')[0], -amount), (target, target.split(':')[0], amount)])

@pytest.mark.parametrize('value', ['NaN','Infinity','-1','0','0.001','1000000.01', True])
def test_exact_boundary_rejects(value):
    with pytest.raises((ValueError, ValidationError)):
        InvoiceCreate(title='Bad', total_amount=value)

def test_29_paise_and_inr_only():
    assert paise('0.29') == 29
    assert paise(0.29) == 29
    with pytest.raises(ValidationError):
        InvoiceCreate(title='USD', total_amount='1.00', currency='USD')

def test_idempotency_conflict_and_overdraw(db):
    first = book(db, 'initial', 100).id
    assert book(db, 'initial', 100).id == first
    with pytest.raises(HTTPException):
        book(db, 'initial', 101)
    with pytest.raises(HTTPException):
        book(db, 'overspend', 101, 'escrow:test', 'entitlement:test')
    assert balance(db, 'escrow:test') == 100

@pytest.mark.parametrize('table', ['journal_accounts','journal_operations','journal_postings'])
def test_history_cannot_be_updated_or_deleted(db, table):
    book(db, 'initial', 100)
    with pytest.raises(DBAPIError):
        db.execute(text(f'DELETE FROM {table}'))
    db.rollback()
    assert balance(db, 'escrow:test') == 100

@pytest.mark.parametrize('amounts', [[100], [100,-99], []])
def test_database_rejects_unbalanced_commit(amounts):
    with temporary_database() as (url, engine):
        migrate(url)
        with pytest.raises(DBAPIError, match='Unbalanced'):
            with engine.begin() as conn:
                opid = uuid.uuid4()
                conn.execute(text("INSERT INTO journal_accounts VALUES ('clearing:test','clearing','INR')"))
                conn.execute(text("INSERT INTO journal_operations(id,operation_key,fingerprint,reference) VALUES (:id,'bad','fingerprint','test')"), {'id':opid})
                for amount in amounts:
                    conn.execute(text("INSERT INTO journal_postings(id,operation_id,account_key,amount_paise) VALUES (:id,:op,'clearing:test',:amount)"), {'id':uuid.uuid4(),'op':opid,'amount':amount})
        with engine.connect() as conn:
            assert conn.execute(text('SELECT count(*) FROM journal_operations')).scalar() == 0

def test_direct_database_overdraft_and_sealed_operation():
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            first = book(db, 'initial', 100).id
            db.rollback()
        with pytest.raises(DBAPIError, match='sealed'):
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO journal_postings VALUES (:id,:op,'escrow:test',1)"), {'id':uuid.uuid4(),'op':first})
        with pytest.raises(DBAPIError, match='overdraw'):
            with engine.begin() as conn:
                opid = uuid.uuid4()
                conn.execute(text("INSERT INTO journal_operations(id,operation_key,fingerprint,reference) VALUES (:id,'bad','fingerprint','test')"), {'id':opid})
                for account, amount in [('escrow:test',-101),('clearing:test',101)]:
                    conn.execute(text('INSERT INTO journal_postings VALUES (:id,:op,:account,:amount)'), {'id':uuid.uuid4(),'op':opid,'account':account,'amount':amount})

@pytest.mark.parametrize('seed', range(5))
def test_generated_sequences_conserve(db, seed):
    rng = random.Random(seed)
    book(db, 'initial', 10000)
    remaining = 10000
    for n in range(30):
        value = rng.randint(1, 700)
        target = rng.choice(['entitlement:test', 'refund:test'])
        if value > remaining:
            with pytest.raises(HTTPException):
                book(db, f'operation:{n}', value, 'escrow:test', target)
        else:
            book(db, f'operation:{n}', value, 'escrow:test', target)
            book(db, f'operation:{n}', value, 'escrow:test', target)
            remaining -= value
        assert balance(db,'escrow:test') == remaining
        assert remaining + balance(db,'entitlement:test') + balance(db,'refund:test') == 10000

def test_failure_after_post_rolls_back(db):
    @atomic_command
    def fail(db):
        post(db,'fault','test',[('clearing:test','clearing',-29),('escrow:test','escrow',29)])
        raise RuntimeError('injected crash')
    with pytest.raises(RuntimeError):
        fail(db)
    assert balance(db,'escrow:test') == 0

@pytest.mark.parametrize('delay', [0, .005, .02])
def test_concurrent_spend_never_overdraws(delay):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    import time
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            book(db, 'initial', 100)
        barrier = Barrier(2)
        def spend(n):
            with Session(engine) as db:
                barrier.wait()
                time.sleep(delay * n)
                try:
                    book(db, f'spend:{n}', 70, 'escrow:test', f'entitlement:{n}')
                    return 200
                except HTTPException as error:
                    return error.status_code
        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(spend,[0,1])) == [200,409]
        with Session(engine) as db:
            assert balance(db,'escrow:test') == 30
            assert balance(db,'entitlement:0') + balance(db,'entitlement:1') == 70
