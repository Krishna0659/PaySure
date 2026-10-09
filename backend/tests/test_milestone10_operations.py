import base64, json, os, subprocess, sys, time, uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session
from pydantic import ValidationError
from app.core.config import Settings, settings
from app.models import (
    MoneyControl,
    NotificationOutbox,
    EmailEvent,
    User,
    Invoice,
    Milestone,
    DurableJob,
    Dispute,
)
from app.core.policy import Actor
from app.services import operations, email_events
from app.services.accounting import balance, project_balance
from tests.test_milestone4_accounting import book
from tests.test_milestone9_lifecycle import mfa
from tests.db_support import temporary_database, migrate


def production():
    return dict(
        _env_file=None,
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY="8d1e4f" * 8,
        DATABASE_URL="postgresql://runtime@postgres/paysure",
        SHARED_RATE_LIMITS=True,
        OPERATIONS_GATE_REQUIRED=True,
        ALLOWED_HOSTS="pay.example.com",
        ALLOWED_ORIGINS="https://pay.example.com",
        FRONTEND_URL="https://pay.example.com",
        CLERK_ISSUER="https://clerk.example.com",
        CLERK_JWKS_URL="https://clerk.example.com/.well-known/jwks.json",
        CLERK_AUTHORIZED_PARTIES="https://pay.example.com",
        EMAIL_PROVIDER="sendgrid",
        EMAIL_FROM="notice@example.com",
        SENDGRID_API_KEY="test-config-only",
        LIVE_MONEY_ENABLED=False,
    )


@pytest.mark.parametrize(
    "change",
    [
        {"DEBUG": True},
        {"ALLOWED_ORIGINS": "*"},
        {"ALLOWED_HOSTS": "*"},
        {"TRUSTED_PROXY_IPS": "*"},
        {"SHARED_RATE_LIMITS": False},
        {"OPERATIONS_GATE_REQUIRED": False},
        {"SENDGRID_API_KEY": ""},
        {"CLERK_JWKS_URL": "https://attacker.test/keys"},
        {"RAZORPAY_KEY_ID": "rzp_test_wrongenvironment"},
        {"LIVE_MONEY_ENABLED": True},
    ],
)
def test_production_rejects_unsafe_configuration(change):
    with pytest.raises(ValidationError):
        Settings(**(production() | change))


def test_production_investigation_mode_and_explicit_openapi(monkeypatch):
    assert not Settings(**production()).LIVE_MONEY_ENABLED
    from app.main import create_app

    monkeypatch.setattr(settings, "OPENAPI_ENABLED", True)
    with TestClient(create_app()) as client:
        assert client.get("/openapi.json").status_code == 200
        assert client.get("/health").headers["x-content-type-options"] == "nosniff"
        assert (
            client.get("/health", headers={"host": "attacker.example"}).status_code
            == 400
        )


def test_shared_quota_across_instances_and_dependency_outage(monkeypatch):
    from app.core import http_controls
    from app.main import create_app

    with temporary_database() as (url, engine):
        migrate(url)
        monkeypatch.setattr(http_controls, "SessionLocal", lambda: Session(engine))
        monkeypatch.setattr(settings, "SHARED_RATE_LIMITS", True)
        monkeypatch.setattr(settings, "HTTP_IP_LIMIT", 2)
        with TestClient(create_app()) as a, TestClient(create_app()) as b:
            assert a.get("/missing").status_code == 404
            assert b.get("/missing").status_code == 404
            assert a.get("/missing").status_code == 429

            def broken():
                raise RuntimeError("dependency unavailable")

            monkeypatch.setattr(http_controls, "SessionLocal", broken)
            assert b.get("/missing").status_code == 503
            assert b.get("/health").status_code == 200


def test_kill_switch_is_audited_and_blocks_business_not_reading(
    db, admin_user, client_user, payment_provider
):
    from app.core.money import require_money_enabled

    with pytest.raises(HTTPException):
        operations.set_money_control(
            db, False, "INCIDENT-42 investigation", actor=mfa(client_user)
        )
    operations.set_money_control(
        db, False, "INCIDENT-42 investigation", actor=mfa(admin_user)
    )
    with pytest.raises(HTTPException):
        require_money_enabled("release", db=db)
    assert operations.metrics(db)["unbalanced_operations"] == 0
    from app.services.payment_service import get_razorpay_client

    assert get_razorpay_client(read_only=True) is not None
    operations.set_money_control(
        db, True, "INCIDENT-42 reviewed recovery", actor=mfa(admin_user)
    )
    require_money_enabled("release", db=db)


def test_signed_email_delivered_bounce_replay_and_tamper(db, client_user, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import hashes, serialization

    private = ec.generate_private_key(ec.SECP256R1())
    key = base64.b64encode(
        private.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    ).decode()
    monkeypatch.setattr(settings, "SENDGRID_WEBHOOK_PUBLIC_KEY", key)
    item = NotificationOutbox(
        operation_key="email-test",
        recipient_id=client_user.id,
        payload={},
        status="provider_accepted",
        provider_reference="message",
    )
    db.add(item)
    db.commit()
    item_id = item.id

    def send(kind, event_id):
        body = json.dumps(
            [
                {
                    "sg_event_id": event_id,
                    "sg_message_id": "message.filter",
                    "event": kind,
                }
            ]
        ).encode()
        ts = str(int(time.time()))
        sig = base64.b64encode(
            private.sign(ts.encode() + body, ec.ECDSA(hashes.SHA256()))
        ).decode()
        email_events.accept(db, body, ts, sig)
        with pytest.raises(HTTPException):
            email_events.accept(db, body + b" ", ts, sig)

    send("delivered", "one")
    send("delivered", "one")
    send("bounce", "two")
    send("delivered", "three")
    assert db.get(NotificationOutbox, item_id).status == "bounced"
    assert db.get(NotificationOutbox, item_id).read_at is None
    assert db.query(EmailEvent).count() == 3


@pytest.mark.parametrize("first", [0, 1])
def test_dispute_release_serialization(first, payment_provider):
    from tests.test_milestone5_payments import make_order, verification
    from app.services.payment_service import verify_payment
    from app.services.milestone_service import submit_milestone, approve_milestone
    from app.services.escrow_service import release_milestone_payment
    from app.services.dispute_service import raise_dispute
    from app.schemas.dispute import DisputeCreate

    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            users = []
            for role in ("client", "freelancer"):
                u = User(
                    clerk_id=role,
                    email=role + "@example.com",
                    full_name=role,
                    role=role,
                    is_active=True,
                    is_onboarded=True,
                )
                db.add(u)
                db.flush()
                users.append(u.id)
            invoice = Invoice(
                invoice_number="RACE",
                title="Race",
                total_amount=100,
                currency="INR",
                status="sent",
                client_id=users[0],
                freelancer_id=users[1],
                created_by_id=users[0],
            )
            db.add(invoice)
            db.flush()
            iid = invoice.id
            m = Milestone(
                invoice_id=iid, title="Work", amount=100, order=1, status="pending"
            )
            db.add(m)
            db.commit()
            mid = m.id
            client = Actor(users[0])
            order = make_order(db, (iid, client))
            verify_payment(db, verification(order), actor=client)
            submit_milestone(db, mid, actor=Actor(users[1]))
            approve_milestone(db, mid, actor=client)
        barrier = Barrier(2)

        def run(index):
            with Session(engine) as db:
                barrier.wait()
                time.sleep(0.03 if index != first else 0)
                try:
                    if index == 0:
                        raise_dispute(
                            db,
                            DisputeCreate(milestone_id=mid, reason="Contested"),
                            actor=client,
                        )
                    else:
                        release_milestone_payment(db, mid, actor=client)
                    return "ok"
                except HTTPException:
                    return "blocked"

        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(run, [0, 1]))
        assert sorted(outcomes) == ["blocked", "ok"]
        with Session(engine) as db:
            if db.query(Dispute).count():
                assert (
                    project_balance(db, iid) == 10000
                    and balance(db, f"entitlement:{users[1]}") == 0
                )
            else:
                assert (
                    project_balance(db, iid) == 0
                    and balance(db, f"entitlement:{users[1]}") == 10000
                )
            assert operations.metrics(db)["unbalanced_operations"] == 0


def test_process_death_rolls_back_postings_and_job_lease_recovers():
    with temporary_database() as (url, engine):
        migrate(url)
        env = os.environ | {
            "DATABASE_URL": url.render_as_string(hide_password=False),
            "CRASH_DB": url.render_as_string(hide_password=False),
            "PYTHONPATH": str(Path(__file__).parents[1]),
        }
        code = """
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.services.accounting import post
with Session(create_engine(os.environ['CRASH_DB'])) as db:
 db.info['project_command_depth']=1
 post(db,'crashed','test',[('clearing:test','clearing',-100),('escrow:test','escrow',100)])
 db.flush()
 os._exit(17)
"""
        assert subprocess.run([sys.executable, "-c", code], env=env).returncode == 17
        with Session(engine) as db:
            assert balance(db, "escrow:test") == 0
            assert (
                db.execute(text("SELECT count(*) FROM journal_operations")).scalar()
                == 0
            )
            item = DurableJob(
                operation_key="death-lease",
                kind="notification_escalation",
                payload={},
                available_at=datetime.now(timezone.utc) - timedelta(seconds=1),
            )
            db.add(item)
            db.commit()
            job_id = item.id
        code = """
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.models import DurableJob
from app.services.durable_work import claim
with Session(create_engine(os.environ['CRASH_DB'])) as db:
 claim(db,DurableJob)
 os._exit(18)
"""
        assert subprocess.run([sys.executable, "-c", code], env=env).returncode == 18
        with Session(engine) as db:
            from app.services.durable_work import claim

            item = db.get(DurableJob, job_id)
            assert item.attempts == 1
            item.lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
            claimed = claim(db, DurableJob)
            assert claimed and db.get(DurableJob, job_id).attempts == 2


def test_representative_concurrent_journal_load():
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            book(db, "load-funding", 10000)

        def spend(n):
            with Session(engine) as db:
                book(db, f"load-release:{n}", 250, "escrow:test", "entitlement:test")

        started = time.monotonic()
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(spend, range(40)))
        with Session(engine) as db:
            assert (
                balance(db, "escrow:test") == 0
                and balance(db, "entitlement:test") == 10000
            )
            assert operations.metrics(db)["unbalanced_operations"] == 0
        print(
            json.dumps(
                {
                    "load_commands": 40,
                    "workers": 8,
                    "seconds": round(time.monotonic() - started, 3),
                    "drift_paise": 0,
                }
            )
        )
