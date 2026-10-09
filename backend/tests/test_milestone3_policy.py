"""M3 adversarial actor/state tests on migrated PostgreSQL, including real races."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from threading import Barrier
from types import SimpleNamespace
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.core.policy import Actor
from app.db.base import Base
from app.models import (
    User,
    UserRole,
    Invoice,
    InvoiceStatus,
    Milestone,
    MilestoneStatus,
    Escrow,
    EscrowStatus,
    Payment,
    PaymentStatus,
    PaymentType,
    Dispute,
    DisputeStatus,
    Application,
    ApplicationStatus,
    Wallet,
    Message,
    Amendment,
)
from app.services import (
    invoice_service,
    milestone_service,
    escrow_service,
    application_service,
    dispute_service,
)
from app.schemas.invoice import InvoiceUpdate
from app.schemas.milestone import MilestoneCreate, MilestoneUpdate
from app.schemas.amendment import AmendmentCreate
from tests.db_support import temporary_database, migrate


def actor(user):
    return Actor(
        user.id, {"sub": user.clerk_id, "v": 2, "iat": int(time.time()), "fva": [0, 0]}
    )


def snapshot(db):
    db.flush()
    return {
        table.name: sorted(repr(tuple(row)) for row in db.execute(sa.select(table)))
        for table in Base.metadata.sorted_tables
    }


@pytest.fixture
def policy_project(db, client_user, freelancer_user):
    inv = Invoice(
        invoice_number="POLICY-" + uuid.uuid4().hex[:12],
        title="Public project title",
        description="Private work terms",
        public_summary="Public scope overview",
        total_amount=100,
        currency="INR",
        created_by_id=client_user.id,
        client_id=client_user.id,
        freelancer_id=freelancer_user.id,
        status=InvoiceStatus.in_progress,
    )
    db.add(inv)
    db.flush()
    ms = Milestone(
        invoice_id=inv.id,
        title="Private delivery",
        amount=100,
        order=1,
        status=MilestoneStatus.approved,
        submission_notes="Private delivery evidence",
        submitted_at=datetime.now(timezone.utc) - timedelta(hours=30),
    )
    escrow = Escrow(
        invoice_id=inv.id, total_amount=100, currency="INR", status=EscrowStatus.funded
    )
    db.add_all([ms, escrow])
    db.flush()
    payment = Payment(
        escrow_id=escrow.id,
        amount=100,
        currency="INR",
        payment_type=PaymentType.deposit,
        status=PaymentStatus.captured,
        razorpay_order_id="order_private",
        razorpay_payment_id="pay_private",
    )
    app = Application(
        invoice_id=inv.id,
        freelancer_id=freelancer_user.id,
        status=ApplicationStatus.accepted,
        proposal_text="Private proposal",
    )
    db.add_all(
        [
            payment,
            app,
            Wallet(
                user_id=client_user.id, balance=0, escrow_balance=100, currency="INR"
            ),
        ]
    )
    db.commit()
    return SimpleNamespace(
        invoice=inv, milestone=ms, escrow=escrow, payment=payment, application=app
    )


@pytest.fixture
def outsider(db):
    user = User(
        clerk_id="outside_subject",
        email="outside@example.com",
        full_name="Outsider",
        role=UserRole.freelancer,
        is_active=True,
        is_onboarded=True,
    )
    db.add(user)
    db.commit()
    return user


@pytest.mark.parametrize(
    "resource",
    [
        "invoice",
        "milestone",
        "milestones",
        "escrow",
        "escrow_invoice",
        "payments",
        "dispute",
        "applications",
        "messages",
        "rating",
        "amendments",
    ],
)
def test_T07_outsider_cannot_read_nested_private_resources(
    db, policy_project, outsider, security_client, signer, resource, client_user
):
    p = policy_project
    case = Dispute(
        milestone_id=p.milestone.id,
        raised_by_id=client_user.id,
        reason="Private case",
        description="Private evidence",
        status=DisputeStatus.closed,
    )
    db.add(case)
    db.commit()
    paths = {
        "invoice": f"invoices/{p.invoice.id}",
        "milestone": f"milestones/{p.milestone.id}",
        "milestones": f"milestones/invoice/{p.invoice.id}",
        "escrow": f"escrow/{p.escrow.id}",
        "escrow_invoice": f"escrow/invoice/{p.invoice.id}",
        "payments": f"payments/escrow/{p.escrow.id}",
        "dispute": f"disputes/{case.id}",
        "applications": f"applications/invoice/{p.invoice.id}",
        "messages": f"messages/invoice/{p.invoice.id}",
        "rating": f"ratings/invoice/{p.invoice.id}",
        "amendments": f"invoices/{p.invoice.id}/amendments",
    }
    before = snapshot(db)
    response = security_client.get(
        "/api/v1/" + paths[resource], headers=signer(sub=outsider.clerk_id)
    )
    assert response.status_code == 403, response.text
    assert snapshot(db) == before


@pytest.mark.parametrize(
    "command",
    [
        "create_milestone",
        "edit_milestone",
        "edit_invoice",
        "send",
        "cancel",
        "terminate",
        "submit",
        "approve",
        "reject",
        "dispute",
        "release",
        "escrow_release",
        "fund",
        "assign",
    ],
)
def test_T08_T11_T17_T22_outsider_mutations_leave_state_unchanged(
    db,
    policy_project,
    outsider,
    security_client,
    signer,
    payment_provider,
    command,
    freelancer_user,
):
    p = policy_project
    calls = {
        "create_milestone": (
            "post",
            "milestones/",
            {"invoice_id": str(p.invoice.id), "title": "Injected", "amount": 1},
        ),
        "edit_milestone": (
            "put",
            f"milestones/{p.milestone.id}",
            {"title": "Injected"},
        ),
        "edit_invoice": ("put", f"invoices/{p.invoice.id}", {"title": "Injected"}),
        "send": ("post", f"invoices/{p.invoice.id}/send", {}),
        "cancel": ("post", f"invoices/{p.invoice.id}/cancel", {}),
        "terminate": ("post", f"invoices/{p.invoice.id}/terminate", {}),
        "submit": ("post", f"milestones/{p.milestone.id}/submit", {}),
        "approve": ("post", f"milestones/{p.milestone.id}/approve", {}),
        "reject": ("post", f"milestones/{p.milestone.id}/reject", {}),
        "dispute": ("post", f"milestones/{p.milestone.id}/dispute", {}),
        "release": ("post", f"milestones/{p.milestone.id}/release", {}),
        "escrow_release": ("post", f"escrow/release/{p.milestone.id}", {}),
        "fund": ("post", f"invoices/{p.invoice.id}/fund", {}),
        "assign": (
            "post",
            f"invoices/{p.invoice.id}/assign",
            {"freelancer_id": str(freelancer_user.id)},
        ),
    }
    method, path, body = calls[command]
    before = snapshot(db)
    response = getattr(security_client, method)(
        "/api/v1/" + path, headers=signer(sub=outsider.clerk_id), json=body
    )
    assert response.status_code == 403, response.text
    assert snapshot(db) == before


@pytest.mark.parametrize(
    "kind,field,value",
    [
        ("invoice", "status", "completed"),
        ("invoice", "total_amount", 1),
        ("invoice", "client_id", str(uuid.uuid4())),
        ("invoice", "freelancer_id", str(uuid.uuid4())),
        ("invoice", "created_by_id", str(uuid.uuid4())),
        ("milestone", "status", "approved"),
        ("milestone", "amount", -10),
        ("milestone", "order", 0),
        ("milestone", "invoice_id", str(uuid.uuid4())),
        ("milestone", "approved_at", "2026-01-01T00:00:00Z"),
    ],
)
def test_T09_T21_T22_privileged_fields_rejected(
    db, policy_project, security_client, signer, kind, field, value
):
    p = policy_project
    target = p.invoice if kind == "invoice" else p.milestone
    before = snapshot(db)
    response = security_client.put(
        f"/api/v1/{kind}s/{target.id}", headers=signer(), json={field: value}
    )
    assert response.status_code == 422, response.text
    assert snapshot(db) == before


@pytest.mark.parametrize("action", ["approve", "release", "escrow_release"])
def test_freelancer_cannot_approve_or_release(
    db,
    policy_project,
    freelancer_user,
    security_client,
    signer,
    payment_provider,
    action,
):
    ms = policy_project.milestone
    if action == "approve":
        ms.status = MilestoneStatus.submitted
        db.commit()
    path = (
        f"escrow/release/{ms.id}"
        if action == "escrow_release"
        else f"milestones/{ms.id}/{action}"
    )
    before = snapshot(db)
    response = security_client.post(
        "/api/v1/" + path, headers=signer(sub=freelancer_user.clerk_id)
    )
    assert response.status_code == 403, response.text
    assert snapshot(db) == before


@pytest.mark.parametrize("path", ["milestones", "escrow"])
def test_release_requires_explicit_prior_approval(
    db, policy_project, security_client, signer, payment_provider, path
):
    ms = policy_project.milestone
    ms.status = MilestoneStatus.submitted
    db.commit()
    before = snapshot(db)
    route = (
        f"milestones/{ms.id}/release"
        if path == "milestones"
        else f"escrow/release/{ms.id}"
    )
    response = security_client.post("/api/v1/" + route, headers=signer())
    assert response.status_code == 400, response.text
    assert snapshot(db) == before


@pytest.mark.parametrize(
    "status", ["funded", "in_progress", "completed", "disputed", "cancelled"]
)
def test_T19_T20_funded_and_terminal_cancellation_denied(
    db, policy_project, client_user, status
):
    p = policy_project
    p.invoice.status = InvoiceStatus(status)
    db.commit()
    before = snapshot(db)
    with pytest.raises(HTTPException):
        invoice_service.cancel_invoice(db, p.invoice.id, actor=actor(client_user))
    assert snapshot(db) == before


def test_public_marketplace_never_serializes_private_data(
    db, policy_project, security_client, signer, outsider
):
    p = policy_project
    p.invoice.freelancer_id = None
    p.invoice.status = InvoiceStatus.funded
    db.commit()
    response = security_client.get("/api/v1/marketplace/")
    assert response.status_code == 200, response.text
    result = response.json()["data"][0]
    assert set(result) == {
        "id",
        "title",
        "public_summary",
        "total_amount",
        "currency",
        "due_date",
    }
    assert (
        "Private" not in response.text
        and "pay_private" not in response.text
        and "@" not in response.text
    )
    assert (
        security_client.get(
            "/api/v1/invoices/", headers=signer(sub=outsider.clerk_id)
        ).json()["data"]
        == []
    )
    assert (
        security_client.get(
            f"/api/v1/invoices/{p.invoice.id}", headers=signer(sub=outsider.clerk_id)
        ).status_code
        == 403
    )


def test_business_commands_recheck_actor_admin_mfa_and_binding(
    db, policy_project, outsider, client_user, admin_user
):
    p = policy_project
    before = snapshot(db)
    for who in [None, actor(outsider), Actor(admin_user.id)]:
        with pytest.raises(HTTPException):
            invoice_service.update_invoice(
                db, p.invoice.id, InvoiceUpdate(title="attack"), actor=who
            )
    with pytest.raises(HTTPException):
        milestone_service.approve_milestone(db, p.milestone.id, actor=actor(outsider))
    with pytest.raises(HTTPException):
        milestone_service.create_milestone(
            db,
            MilestoneCreate(invoice_id=p.invoice.id, title="late", amount=1),
            actor=actor(client_user),
        )
    with pytest.raises(HTTPException):
        invoice_service.update_invoice(
            db,
            p.invoice.id,
            InvoiceUpdate(title="admin override"),
            actor=actor(admin_user),
        )
    assert snapshot(db) == before


def test_all_reads_and_disabled_autoapproval_do_not_write(
    db, policy_project, security_client, signer, payment_provider
):
    p = policy_project
    p.milestone.status = MilestoneStatus.submitted
    db.commit()
    before = snapshot(db)
    paths = [
        "users/me",
        "users/me/dashboard",
        "wallet",
        "wallet/transactions",
        "payments/summary",
        "invoices/",
        f"invoices/{p.invoice.id}",
        f"milestones/{p.milestone.id}",
        f"escrow/{p.escrow.id}",
        f"payments/escrow/{p.escrow.id}",
        "marketplace/",
    ]
    for path in paths:
        response = security_client.get("/api/v1/" + path, headers=signer())
        assert response.status_code == 200, (path, response.text)
    milestone_service.check_and_apply_auto_approval(db, p.milestone)
    assert snapshot(db) == before


def test_first_identity_read_does_not_provision(db, security_client, signer):
    headers = signer(sub="brand_new_subject")
    before = snapshot(db)
    assert security_client.get("/api/v1/users/me", headers=headers).status_code == 401
    assert snapshot(db) == before
    assert (
        security_client.post("/api/v1/users/me/sync", headers=headers).status_code
        == 200
    )
    assert db.query(User).count() == 1


def test_mutual_amendment_needs_other_party_and_rejects_financial_changes(
    db, policy_project, client_user, freelancer_user
):
    p = policy_project
    amendment = invoice_service.propose_amendment(
        db,
        p.invoice.id,
        AmendmentCreate(description="Mutually revised scope"),
        actor=actor(client_user),
    )
    before = snapshot(db)
    with pytest.raises(HTTPException):
        invoice_service.decide_amendment(
            db, amendment.id, accept=True, actor=actor(client_user)
        )
    assert snapshot(db) == before
    invoice_service.decide_amendment(
        db, amendment.id, accept=True, actor=actor(freelancer_user)
    )
    assert p.invoice.description == "Mutually revised scope"
    assert amendment.decided_by_id == freelancer_user.id
    with pytest.raises(HTTPException):
        invoice_service.decide_amendment(
            db, amendment.id, accept=True, actor=actor(freelancer_user)
        )


@pytest.mark.parametrize(
    "role,active,onboarded,state",
    [
        ("client", True, True, "funded"),
        ("admin", True, True, "funded"),
        ("freelancer", False, True, "funded"),
        ("freelancer", True, False, "funded"),
        ("freelancer", True, True, "sent"),
    ],
)
def test_T50_application_eligibility(
    db, policy_project, outsider, role, active, onboarded, state
):
    p = policy_project
    p.invoice.freelancer_id = None
    p.invoice.status = InvoiceStatus(state)
    outsider.role = UserRole(role)
    outsider.is_active = active
    outsider.is_onboarded = onboarded
    db.commit()
    before = snapshot(db)
    with pytest.raises(HTTPException):
        application_service.apply_to_invoice(db, p.invoice.id, actor=actor(outsider))
    assert snapshot(db) == before


def seed_race(engine):
    with Session(engine) as db:
        users = [
            User(
                clerk_id=f"race_{i}",
                email=f"race{i}@example.com",
                full_name="Race fixture",
                role=UserRole.client if i == 0 else UserRole.freelancer,
                is_active=True,
                is_onboarded=True,
            )
            for i in range(3)
        ]
        db.add_all(users)
        db.flush()
        invoice = Invoice(
            invoice_number="RACE",
            title="Race",
            total_amount=100,
            currency="INR",
            created_by_id=users[0].id,
            client_id=users[0].id,
            status=InvoiceStatus.funded,
        )
        db.add(invoice)
        db.flush()
        db.add_all(
            [
                Escrow(
                    invoice_id=invoice.id, total_amount=100, status=EscrowStatus.funded
                ),
                Milestone(
                    invoice_id=invoice.id,
                    title="Work",
                    amount=100,
                    order=1,
                    status=MilestoneStatus.pending,
                ),
            ]
        )
        applications = [
            Application(
                invoice_id=invoice.id,
                freelancer_id=u.id,
                status=ApplicationStatus.pending,
            )
            for u in users[1:]
        ]
        db.add_all(applications)
        db.commit()
        return invoice.id, actor(users[0]), [a.id for a in applications]


@pytest.mark.parametrize("delay", [0, 0.01, 0.03])
def test_T51_concurrent_acceptance_has_one_winner(delay):
    with temporary_database() as (url, engine):
        migrate(url)
        invoice_id, who, ids = seed_race(engine)
        barrier = Barrier(2)

        def accept(index):
            with Session(engine) as db:
                barrier.wait(timeout=10)
                if index == 0:
                    time.sleep(delay)
                try:
                    application_service.approve_application(db, ids[index], actor=who)
                    return 200
                except HTTPException as exc:
                    return exc.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(accept, [0, 1]))
        assert sorted(results) == [200, 409]
        with Session(engine) as db:
            applications = db.query(Application).all()
            assert sorted(a.status.value for a in applications) == [
                "accepted",
                "rejected",
            ]
            winner = next(
                a for a in applications if a.status == ApplicationStatus.accepted
            )
            assert db.get(Invoice, invoice_id).freelancer_id == winner.freelancer_id
            assert db.get(Invoice, invoice_id).status == InvoiceStatus.in_progress


def test_assignment_failure_rolls_back_all_changes():
    with temporary_database() as (url, engine):
        migrate(url)
        invoice_id, who, ids = seed_race(engine)

        def fail(conn, cursor, statement, parameters, context, executemany):
            if statement.startswith("UPDATE applications"):
                raise RuntimeError("injected assignment failure")

        sa.event.listen(engine, "before_cursor_execute", fail)
        try:
            with Session(engine) as db:
                with pytest.raises(RuntimeError, match="injected"):
                    application_service.approve_application(db, ids[0], actor=who)
        finally:
            sa.event.remove(engine, "before_cursor_execute", fail)
        with Session(engine) as db:
            assert db.get(Invoice, invoice_id).freelancer_id is None
            assert db.get(Invoice, invoice_id).status == InvoiceStatus.funded
            assert {a.status for a in db.query(Application)} == {
                ApplicationStatus.pending
            }
            assert db.query(Milestone).one().status == MilestoneStatus.pending
