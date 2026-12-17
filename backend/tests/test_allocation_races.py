"""Committed rows and independent sessions, never the savepoint fixture."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.core.policy import Actor
from app.models import User, UserRole, Invoice, Milestone, Dispute
from app.schemas.dispute import DisputeCreate
from app.services import milestone_service as work, dispute_service as disputes
from app.services import durable_work as jobs, payment_service
from app.services.accounting import project_balance
from app.services.operations import metrics
from app.services.escrow_service import release_milestone_payment
from tests.db_support import migrate, temporary_database
from tests.test_milestone5_payments import make_order, verification
from tests.test_milestone7_workers import submit_with_policy, make_due


def seed(db):
    actors = []
    for n, role in enumerate((UserRole.client, UserRole.freelancer), 1):
        user = User(id=UUID(int=n), clerk_id="race_" + role.value,
                    email=role.value + "@example.invalid", full_name="Fixture",
                    role=role, is_active=True, is_onboarded=True, is_verified=True)
        db.add(user)
        actors.append(Actor(user.id))
    db.flush()
    client, freelancer = actors
    invoice = Invoice(id=UUID(int=3), invoice_number="ISO1", title="Allocation",
                      total_amount=100, currency="INR", status="sent",
                      client_id=client.user_id, freelancer_id=freelancer.user_id,
                      created_by_id=client.user_id)
    db.add(invoice)
    db.flush()
    milestone = Milestone(id=UUID(int=4), invoice_id=invoice.id, title="First",
                          amount=100, order=1, status="pending")
    db.add(milestone)
    db.commit()
    ids = invoice.id, milestone.id
    order = make_order(db, (ids[0], client))
    payment_service.verify_payment(db, verification(order), actor=client)
    return *ids, client, freelancer


@pytest.mark.parametrize("scenario", ["approval", "dispute", "release"])
def test_allocation_race(scenario, payment_provider):
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            invoice, milestone, client, freelancer = seed(db)
            if scenario == "dispute":
                job = submit_with_policy(db, (invoice, milestone, None, client, freelancer, None))
                make_due(db, job, client)
            else:
                work.submit_milestone(db, milestone, actor=freelancer)
                if scenario == "release":
                    work.approve_milestone(db, milestone, actor=client)
        barrier = Barrier(2)

        def compete(n):
            with Session(engine) as db:
                barrier.wait(timeout=10)
                try:
                    if scenario == "approval":
                        work.approve_milestone(db, milestone, actor=client)
                    elif scenario == "release":
                        release_milestone_payment(db, milestone, actor=client)
                    elif n:
                        disputes.raise_dispute(db, DisputeCreate(
                            milestone_id=milestone, reason="Review requested"), actor=client)
                    else:
                        assert jobs.run_job_once(db)
                    return True
                except HTTPException as exc:
                    assert exc.status_code in (400, 409)
                    return False

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(compete, [0, 1]))
        with Session(engine) as db:
            state = db.get(Milestone, milestone).status
            funds = project_balance(db, invoice)
            cases = db.query(Dispute).count()
            if scenario == "approval":
                assert sum(results) == 1 and state == "approved" and funds == 10000
            elif scenario == "release":
                assert any(results) and state == "released" and funds == 0
            else:
                assert (state, funds, cases) in {("disputed", 10000, 1), ("released", 0, 0)}
            alarms = metrics(db)
            for key in ("unbalanced_operations", "negative_protected_accounts",
                        "escrow_state_drift", "reconciliation_open"):
                assert alarms[key] == 0


def test_reviewed_refund_racing_release(payment_provider):
    import time
    from app.models import SettlementDecision
    from app.schemas.dispute import DisputeResolve
    from app.services.accounting import balance
    from tests.test_milestone6_settlements import mature
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            invoice, milestone, client, freelancer = seed(db)
            admin = User(clerk_id="race_admin", email="admin@example.invalid",
                         full_name="Reviewer", role=UserRole.admin, is_active=True,
                         is_onboarded=True, is_verified=True)
            db.add(admin)
            db.commit()
            reviewer = Actor(admin.id, {"sub":admin.clerk_id,"v":2,
                                        "iat":int(time.time()),"fva":[0,0]})
            work.submit_milestone(db, milestone, actor=freelancer)
            work.approve_milestone(db, milestone, actor=client)
            case = disputes.raise_dispute(db, DisputeCreate(
                milestone_id=milestone, reason="Review allocation"), actor=client)
            case_id = case.id
            disputes.case_evidence(db, case_id, "Client evidence", actor=client)
            disputes.case_evidence(db, case_id, "Freelancer evidence", actor=freelancer)
            disputes.review_dispute(db, case_id, actor=reviewer)
            mature(db, case)
        barrier = Barrier(2)
        def compete(refund):
            with Session(engine) as db:
                barrier.wait(timeout=10)
                if refund:
                    disputes.resolve_dispute(db, case_id, DisputeResolve(
                        status="resolved_refund",admin_notes="Refund disputed work"), actor=reviewer)
                else:
                    with pytest.raises(HTTPException) as error:
                        release_milestone_payment(db, milestone, actor=client)
                    assert error.value.status_code in (400,409)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(compete, [True, False]))
        with Session(engine) as db:
            assert db.query(SettlementDecision).count() == 1
            assert balance(db, f"refund:{invoice}") == 10000
            assert balance(db, f"entitlement:{freelancer.user_id}") == 0
            assert project_balance(db, invoice) == 0
            assert metrics(db)["unbalanced_operations"] == 0


def test_dispatch_process_dies_after_provider_acceptance(payment_provider, monkeypatch, tmp_path):
    import json
    import os
    import subprocess
    import sys
    import time
    from unittest.mock import Mock
    from app.core.config import settings
    from app.models import SettlementIntent
    from app.services import provider_settlement as provider, settlement_service as settlement
    from app.services.accounting import balance
    monkeypatch.setattr(settings, "ROUTE_SETTLEMENT_APPROVED", True)
    monkeypatch.setattr(settings, "ROUTE_APPROVAL_REF", "TEST FIXTURE ONLY")
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            invoice, milestone, client, freelancer = seed(db)
            proposal = settlement.request_exit(db, invoice, {str(milestone):0}, actor=client)
            settlement.accept_exit(db, proposal.id, actor=freelancer)
            client = Actor(client.user_id, {"sub":"race_client","v":2,"iat":int(time.time()),"fva":[0,0]})
            key = provider.reserve(db, invoice, "refund", 4000, "restart", actor=client).id
        receipt = tmp_path / "accepted.json"
        # Process death between simulated remote acceptance and local accounting.
        code = """
import json, os, sys
from pathlib import Path
from types import SimpleNamespace
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy import create_engine
url=make_url(os.environ["DATABASE_URL"])
assert url.host in ("127.0.0.1","localhost","postgres") and url.database.startswith("paysure_test_migration_")
sys.modules["razorpay"]=SimpleNamespace()
from app.core.config import settings
from app.services import provider_settlement as p
def accept(request):
    with Path(sys.argv[1]).open("x") as receipt:
        json.dump(dict(id="rfnd_test_accepted",amount=request["amount"],currency="INR",
                       payment_id=request["payment"],status="processed",
                       notes={"paysure_intent":request["id"]}),receipt)
    os._exit(37)
p.adapter=lambda:SimpleNamespace(create=accept)
settings.RAZORPAY_KEY_ID="rzp_test_fixture"
settings.RAZORPAY_KEY_SECRET="test-only-payment-secret"
settings.LIVE_MONEY_ENABLED=settings.PAYMENT_OPERATING_MODEL_APPROVED=settings.ROUTE_SETTLEMENT_APPROVED=True
settings.PAYMENT_OPERATING_MODEL_APPROVAL_REF=settings.ROUTE_APPROVAL_REF="TEST FIXTURE ONLY"
with Session(create_engine(url)) as db:
    p.dispatch_once(db)
"""
        env = dict(os.environ, DATABASE_URL=url.render_as_string(hide_password=False),APP_ENV="test")
        assert subprocess.run([sys.executable,"-c",code,str(receipt)],env=env,timeout=60).returncode == 37
        adapter = Mock()
        adapter.reconcile.return_value = json.loads(receipt.read_text())
        monkeypatch.setattr(provider, "adapter", lambda: adapter)
        with Session(engine) as db:
            assert db.get(SettlementIntent,key).status == "sending"
            assert not provider.dispatch_once(db)
            provider.reconcile_intent(db,key)
            provider.reconcile_intent(db,key)
            adapter.create.assert_not_called()
            assert db.get(SettlementIntent,key).status == "succeeded"
            assert balance(db,f"reservation:{key}") == 0
            assert balance(db,f"refund:{invoice}") == 6000
            assert metrics(db)["unbalanced_operations"] == 0
