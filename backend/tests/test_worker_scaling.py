"""PostgreSQL integration tests using disposable databases and test-owned adapters."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.commands import worker
from app.core.config import settings
from app.models import SettlementIntent
from app.services import provider_settlement as provider
from tests.db_support import temporary_database, migrate
from tests.test_milestone5_payments import setup_payment
from tests.test_milestone6_settlements import funded
from tests.test_milestone8_provider import release_first, route


@pytest.mark.parametrize("count", ["0", "-1", "9", "1.2"])
def test_invalid_concurrency(count):
    with pytest.raises(ValueError):
        worker.configuration({"WORKER_CONCURRENCY": count})


def test_role_selection_and_stop(monkeypatch):
    assert worker.configuration({"WORKER_CONCURRENCY": "4", "WORKER_ROLES": "jobs,inbox,jobs"}) == (4, ("jobs", "inbox"))
    with pytest.raises(ValueError):
        worker.configuration({"WORKER_ROLES": "inbx"})
    stop = Event()
    calls = []
    monkeypatch.setattr(worker, "report", lambda key, status: calls.append(status))
    monkeypatch.setitem(worker.HANDLERS, "jobs", lambda db: stop.set())
    monkeypatch.setitem(worker.HANDLERS, "inbox", lambda db: calls.append("unexpected"))
    worker.lane(stop, 0, ("jobs", "inbox"))
    assert calls == ["running", "stopped"]


def test_reconcile_election(monkeypatch):
    with temporary_database() as (url, engine):
        migrate(url)
        monkeypatch.setattr(worker, "engine", engine)
        monkeypatch.setattr(worker, "SessionLocal", sessionmaker(bind=engine))
        scan = Mock()
        monkeypatch.setattr(worker, "reconcile_all", scan)
        monkeypatch.setattr(worker, "reconcile_payments", Mock())
        barrier = Barrier(4)
        def contend(_):
            barrier.wait(timeout=10)
            return worker.reconcile_due()
        with ThreadPoolExecutor(4) as pool:
            assert sum(pool.map(contend, range(4))) == 1
        scan.assert_called_once()
        assert not worker.reconcile_due()
        with engine.begin() as conn:
            conn.execute(text("UPDATE worker_heartbeats SET seen_at=now()-interval '6 minutes'"))
        assert worker.reconcile_due()


def test_scope_change_blocks_transport(db, funded, route, monkeypatch):
    actor, adapter = route
    release_first(db, funded)
    key = provider.reserve(db, funded[0], "transfer", 4000, "scope", actor=actor).id
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_another")
    assert not provider.dispatch_once(db)
    with pytest.raises(HTTPException):
        provider.dispatch(db, key)
    with pytest.raises(HTTPException):
        provider.reconcile_intent(db, key)
    assert adapter.calls == 0
    assert db.get(SettlementIntent, key).status == "reserved"


def test_restart_after_sending_never_recreates(db, funded, route):
    actor, adapter = route
    release_first(db, funded)
    key = provider.reserve(db, funded[0], "transfer", 4000, "restart", actor=actor).id
    request = provider.prepare_dispatch(db, key)
    adapter.create(request)  # Lose response before evidence transaction.
    db.expire_all()
    assert not provider.dispatch_once(db)
    provider.dispatch(db, key)
    assert adapter.calls == 1
    provider.reconcile_intent(db, key)
    assert db.get(SettlementIntent, key).status == "succeeded"
    assert adapter.calls == 1



@pytest.mark.parametrize("state,amount", [("reversed", 1), ("partially_reversed", 0),
                                          ("partially_reversed", 4000)])
def test_contradictory_reversal_rolls_back(db, funded, route, state, amount):
    actor, adapter = route
    release_first(db, funded)
    key = provider.reserve(db, funded[0], "transfer", 4000, "ambiguous", actor=actor).id
    request = provider.prepare_dispatch(db, key)
    evidence = adapter.create(request)
    evidence.update(status=state, amount_reversed=amount)
    with pytest.raises(HTTPException):
        provider.apply_evidence(db, key, evidence)
    item = db.get(SettlementIntent, key)
    assert item.status == "sending" and item.reversal_paise == 0


def test_provider_throttling_keeps_unknown(db, funded, route, monkeypatch):
    actor, adapter = route
    release_first(db, funded)
    key = provider.reserve(db, funded[0], "transfer", 4000, "rate-limit", actor=actor).id
    create = Mock(side_effect=HTTPException(429, "throttled"))
    monkeypatch.setattr(adapter, "create", create)
    provider.dispatch(db, key)
    provider.dispatch(db, key)
    create.assert_called_once()
    assert db.get(SettlementIntent, key).status == "unknown"


def test_late_failure_cannot_reverse_verified_capture(db, setup_payment):
    import hashlib
    import hmac
    import json
    from tests.test_milestone5_payments import make_order, verification
    from app.services import payment_inbox, payment_service
    from app.services.accounting import project_balance
    from app.models import Payment, PaymentInbox
    order = make_order(db, setup_payment)
    payment_service.verify_payment(db, verification(order), actor=setup_payment[1])
    entity = {"id":"pay_"+order["razorpay_order_id"],"order_id":order["razorpay_order_id"],
              "amount":10000,"currency":"INR","status":"failed","captured":False}
    raw = json.dumps({"event":"payment.failed","payload":{"payment":{"entity":entity}}}).encode()
    signature = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    payment_inbox.accept_event(db, raw, signature, "late-failure")
    assert payment_inbox.run_once(db)
    assert db.query(PaymentInbox).one().status == "done"
    assert db.query(Payment).one().status == "captured"
    assert project_balance(db, setup_payment[0]) == 10000
