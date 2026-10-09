from contextlib import contextmanager

@contextmanager
def authenticated_socket(http,url,token):
    with http.websocket_connect(url) as ws:
        ws.send_json({'type':'authenticate','token':token})
        assert ws.receive_json()=={'type':'authenticated'}
        yield ws

from app.core.policy import Actor

"""Milestone 1 acceptance tests. RSA tokens exercise production verification.

Only the JWKS HTTPS transport is replaced. No verifier/auth dependency overrides.
Audit mapping: T02-T06, T40, T48, T55-T56, T59, T63.
"""

import builtins
import hashlib
import hmac
import json
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
import jwt
from starlette.websockets import WebSocketDisconnect

from app.core import security
from app.core.config import settings
from app.core.money import require_money_enabled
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
    SecurityEvent,
    Wallet,
    WalletTransaction,
    Dispute,
    DisputeStatus,
)
from app.services import (
    payment_service,
    escrow_service,
    wallet_service,
    webhook_service,
)
from app.schemas.payment import PaymentVerify
from app.commands.bootstrap_admin import bootstrap_admin


def test_configured_authentication_works(security_client, signer, client_user):
    r = security_client.get("/api/v1/users/me", headers=signer())
    assert r.status_code == 200
    assert r.json()["data"]["id"] == str(client_user.id)
    assert signer.fetched == [settings.CLERK_JWKS_URL]


@pytest.mark.parametrize(
    "token",
    [
        "test_token_admin",
        "test_token_client",
        "this.is.fake",
        "eyJhbGciOiJub25lIn0.eyJzdWIiOiJhZG1pbiJ9.",
    ],
)
def test_T02_unsigned_tokens_fail(security_client, signer, token, db):
    assert (
        security_client.get(
            "/api/v1/users/me", headers={"Authorization": "Bearer " + token}
        ).status_code
        == 401
    )
    assert db.query(User).count() == 0
    assert signer.fetched == []


@pytest.mark.parametrize(
    "claim", ["sub", "iss", "exp", "nbf", "iat", "sid", "v", "azp"]
)
def test_T56_missing_required_claims_fail(security_client, signer, claim):
    assert (
        security_client.get(
            "/api/v1/users/me", headers=signer(omit=[claim])
        ).status_code
        == 401
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"sub": ""},
        {"sub": 123},
        {"sid": ""},
        {"v": 1},
        {"azp": "https://evil.example"},
        {"aud": "another-service"},
        {"exp": int(time.time()) - 60},
        {"nbf": int(time.time()) + 600},
        {"iat": int(time.time()) + 600},
        {"exp": "9999999999"},
    ],
)
def test_T63_invalid_claims_rejected(security_client, signer, changes):
    assert (
        security_client.get(
            "/api/v1/users/me", headers=signer(changes=changes)
        ).status_code
        == 401
    )


def test_T63_wrong_algorithm_and_signature_fail(security_client, signer, rsa_keys):
    assert (
        security_client.get(
            "/api/v1/users/me", headers=signer(algorithm="HS256")
        ).status_code
        == 401
    )
    # Wrong private key with the legitimate kid must still fail the RSA signature.
    token = signer()["Authorization"].split()[1]
    forged = jwt.encode(
        jwt.decode(token, options={"verify_signature": False}),
        rsa_keys[2][0],
        algorithm="RS256",
        headers={"kid": "trusted"},
    )
    assert (
        security_client.get(
            "/api/v1/users/me", headers={"Authorization": "Bearer " + forged}
        ).status_code
        == 401
    )


def test_T55_attacker_issuer_never_selects_jwks(security_client, signer, admin_user):
    r = security_client.get(
        "/api/v1/admin/stats",
        headers=signer(
            sub=admin_user.clerk_id, changes={"iss": "https://attacker.example"}, key=2
        ),
    )
    assert r.status_code == 401
    assert signer.fetched == []


def test_expected_audience_required_when_configured(
    security_client, signer, client_user, monkeypatch
):
    monkeypatch.setattr(settings, "CLERK_AUDIENCE", "paysure-api")
    for changes in ({}, {"aud": "other"}):
        assert (
            security_client.get(
                "/api/v1/users/me", headers=signer(changes=changes)
            ).status_code
            == 401
        )
    for aud in ("paysure-api", ["paysure-api", "other"]):
        assert (
            security_client.get(
                "/api/v1/users/me", headers=signer(changes={"aud": aud})
            ).status_code
            == 200
        )


def test_missing_trust_config_fails_closed(security_client, signer, monkeypatch):
    token = signer()
    monkeypatch.setattr(settings, "CLERK_JWKS_URL", "")
    assert security_client.get("/api/v1/users/me", headers=token).status_code == 503
    assert signer.fetched == []


def test_key_rotation_refresh_cooldown_and_no_stale_trust(
    signer, rsa_keys, monkeypatch
):
    clock = [1000.0]
    monkeypatch.setattr(security.time, "monotonic", lambda: clock[0])
    security.decode_clerk_token(signer()["Authorization"].split()[1])
    rotated = signer(key=1)["Authorization"].split()[1]
    for _ in range(10):
        with pytest.raises(HTTPException) as exc:
            security.decode_clerk_token(rotated)
        assert exc.value.status_code == 401
    assert len(signer.fetched) == 1
    clock[0] += 31
    calls = []

    def rotate(url):
        calls.append(url)
        return {"rotated": rsa_keys[1][1]}

    monkeypatch.setattr(security, "_fetch_jwks", rotate)
    assert security.decode_clerk_token(rotated)["sub"] == "test_clerk_client"
    assert len(calls) == 1
    # The removed key is no longer trusted, even though its token has not expired.
    with pytest.raises(HTTPException):
        security.decode_clerk_token(signer()["Authorization"].split()[1])
    clock[0] += 301

    def unavailable(url):
        calls.append(url)
        raise OSError("offline")

    monkeypatch.setattr(security, "_fetch_jwks", unavailable)
    for _ in range(5):
        with pytest.raises(HTTPException) as exc:
            security.decode_clerk_token(rotated)
        assert exc.value.status_code == 503
    assert len(calls) == 2


def test_jwks_transport_rejects_redirects_and_oversized_response(monkeypatch):
    with pytest.raises(ValueError):
        security._NoRedirect().redirect_request(
            None, None, 302, "", {}, "https://attacker.example"
        )

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, maximum):
            return b"x" * maximum

    monkeypatch.setattr(
        security.urllib.request,
        "build_opener",
        lambda *a: SimpleNamespace(open=lambda *a, **kw: Response()),
    )
    with pytest.raises(ValueError, match="too large"):
        security._fetch_jwks("https://trusted.clerk.example/.well-known/jwks.json")


@pytest.mark.parametrize("active", [True, False])
def test_email_does_not_link_identity(security_client, signer, client_user, db, active):
    client_user.is_active = active
    db.commit()
    old_subject = client_user.clerk_id
    r = security_client.post(
        "/api/v1/users/me/sync",
        headers=signer(sub="new_subject", changes={"email": client_user.email}),
    )
    assert r.status_code == (409 if active else 403)
    db.refresh(client_user)
    assert client_user.clerk_id == old_subject
    assert db.query(User).count() == 1


def test_disabled_http_account_cannot_mutate_metadata(
    security_client, signer, client_user, db
):
    client_user.is_active = False
    db.commit()
    r = security_client.get(
        "/api/v1/users/me",
        headers=signer(changes={"name": "Changed", "email": "changed@example.com"}),
    )
    assert r.status_code == 403
    db.refresh(client_user)
    assert client_user.email == "client@example.com"
    assert client_user.full_name == "Test User"


@pytest.fixture
def project(db, client_user, freelancer_user):
    inv = Invoice(
        title="Milestone 1 test",
        invoice_number="M1-TEST",
        total_amount=100,
        currency="INR",
        client_id=client_user.id,
        freelancer_id=freelancer_user.id,
        status=InvoiceStatus.sent,
    )
    db.add(inv)
    db.flush()
    milestone = Milestone(
        invoice_id=inv.id,
        title="Delivery",
        order=1,
        amount=100,
        status=MilestoneStatus.submitted,
        submitted_at=datetime.now(timezone.utc) - timedelta(hours=25),
    )
    escrow = Escrow(
        invoice_id=inv.id, total_amount=100, currency="INR", status=EscrowStatus.created
    )
    db.add_all([milestone, escrow])
    db.commit()
    return inv, milestone, escrow


def test_T48_disabled_websocket_user_rejected(
    security_client, signer, project, client_user, db
):
    client_user.is_active = False
    db.commit()
    token = signer()["Authorization"].split()[1]
    with pytest.raises(WebSocketDisconnect) as exc:
        with authenticated_socket(security_client, f"/api/v1/ws/chat/{project[0].id}", token):
            pytest.fail("disabled connection accepted")
    assert exc.value.code == 4003


def test_websocket_rechecks_disabled_account_after_connect(
    security_client, signer, project, client_user, db
):
    token = signer()["Authorization"].split()[1]
    with authenticated_socket(security_client, f"/api/v1/ws/chat/{project[0].id}", token) as ws:
        client_user.is_active = False
        db.commit()
        ws.send_json({"content": "must not persist"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4003
    from app.models import Message

    assert db.query(Message).count() == 0


@pytest.mark.parametrize(
    "body",
    [
        {"role": "admin"},
        {"role": None},
        {"is_onboarded": False},
        {"is_onboarded": True},
        {"is_active": True},
    ],
)
def test_T03_T04_T05_protected_profile_fields_rejected(
    security_client, signer, client_user, db, body
):
    r = security_client.put("/api/v1/users/me", headers=signer(), json=body)
    assert r.status_code == 422
    db.refresh(client_user)
    assert client_user.role == UserRole.client and client_user.is_onboarded is True


@pytest.mark.parametrize("role", ["client", "freelancer"])
def test_onboarding_completed_once_by_server(
    security_client, signer, client_user, db, role
):
    client_user.is_onboarded = False
    db.commit()
    body = {"role": role, "full_name": "Alice"}
    first = security_client.post(
        "/api/v1/users/me/onboarding", headers=signer(), json=body
    )
    assert first.status_code == 200 and first.json()["data"]["is_onboarded"] is True
    body["role"] = "freelancer" if role == "client" else "client"
    assert (
        security_client.post(
            "/api/v1/users/me/onboarding", headers=signer(), json=body
        ).status_code
        == 409
    )
    db.refresh(client_user)
    assert client_user.role.value == role


@pytest.mark.parametrize(
    "body",
    [
        {"role": "admin", "full_name": "Alice"},
        {"role": "client", "full_name": "Alice", "is_onboarded": False},
    ],
)
def test_T03_admin_onboarding_and_completion_input_rejected(
    security_client, signer, client_user, db, body
):
    client_user.is_onboarded = False
    db.commit()
    assert (
        security_client.post(
            "/api/v1/users/me/onboarding", headers=signer(), json=body
        ).status_code
        == 422
    )
    db.refresh(client_user)
    assert client_user.role == UserRole.client and not client_user.is_onboarded


@pytest.mark.parametrize(
    "fva", [None, [0, -1], [0, 11], [11, 0], [True, 0], [0], "mfa"]
)
def test_admin_requires_recent_second_factor(security_client, signer, admin_user, fva):
    assert (
        security_client.get(
            "/api/v1/admin/stats",
            headers=signer(sub=admin_user.clerk_id, changes={"fva": fva}),
        ).status_code
        == 403
    )


def test_T59_privileged_auth(security_client, signer, client_user, admin_user):
    assert security_client.get("/api/v1/admin/stats").status_code == 401
    assert (
        security_client.get("/api/v1/admin/stats", headers=signer()).status_code == 403
    )
    assert (
        security_client.get(
            "/api/v1/admin/stats", headers=signer(sub=admin_user.clerk_id)
        ).status_code
        == 200
    )
    assert (
        security_client.get(
            "/api/v1/admin/stats",
            headers=signer(sub=admin_user.clerk_id, changes={"act": {"sub": "actor"}}),
        ).status_code
        == 403
    )


def test_admin_bootstrap_controlled_and_atomic(db, client_user, monkeypatch):
    args = dict(
        clerk_id=client_user.clerk_id,
        confirmation=client_user.clerk_id,
        reason="approved change ticket TEST-1",
        operator="test-operator",
    )
    with pytest.raises(ValueError, match="disabled"):
        bootstrap_admin(db, **args)
    monkeypatch.setattr(settings, "ADMIN_BOOTSTRAP_ENABLED", True)
    with pytest.raises(ValueError, match="confirmation"):
        bootstrap_admin(db, **{**args, "confirmation": "wrong"})
    event_id = bootstrap_admin(db, **args)
    db.refresh(client_user)
    assert client_user.role == UserRole.admin
    event = db.get(SecurityEvent, event_id)
    assert event.actor == "test-operator" and event.target_id == str(client_user.id)
    with pytest.raises(ValueError, match="already exists"):
        bootstrap_admin(db, **args)
    assert db.query(SecurityEvent).count() == 1


def test_bootstrap_cannot_override_disabled_account(db, client_user, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_BOOTSTRAP_ENABLED", True)
    client_user.is_active = False
    db.commit()
    with pytest.raises(ValueError, match="active onboarded"):
        bootstrap_admin(
            db,
            clerk_id=client_user.clerk_id,
            confirmation=client_user.clerk_id,
            reason="approval TEST-2",
            operator="test-operator",
        )
    assert client_user.role == UserRole.client
    assert db.query(SecurityEvent).count() == 0


def test_T06_synthetic_deposit_removed(security_client, signer, client_user, db):
    assert (
        security_client.post(
            "/api/v1/wallet/deposit", headers=signer(), json={"amount": 100000}
        ).status_code
        == 404
    )
    assert not hasattr(wallet_service, "deposit_to_wallet")
    assert db.query(Wallet).count() == db.query(WalletTransaction).count() == 0


def test_T40_money_default_off_without_writes(security_client, signer, project, db):
    inv, milestone, escrow = project
    response = security_client.post(
        "/api/v1/payments/create-order",
        headers=signer(),
        json={"invoice_id": str(inv.id), "amount": 100},
    )
    assert response.status_code == 503
    assert db.query(Payment).count() == 0
    assert (
        security_client.post(
            f"/api/v1/invoices/{inv.id}/fund", headers=signer()
        ).status_code
        == 503
    )
    assert (
        security_client.post(
            f"/api/v1/milestones/{milestone.id}/release", headers=signer()
        ).status_code
        == 503
    )
    db.refresh(milestone)
    assert milestone.status == MilestoneStatus.submitted
    assert db.query(Wallet).count() == 0


@pytest.mark.parametrize("operation", ["capture", "release", "refund", "payout"])
def test_each_money_operation_requires_switch_and_approval(monkeypatch, operation):
    for live, approved, ref in [
        (False, True, "ticket"),
        (True, False, "ticket"),
        (True, True, ""),
    ]:
        monkeypatch.setattr(settings, "LIVE_MONEY_ENABLED", live)
        monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVED", approved)
        monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVAL_REF", ref)
        with pytest.raises(HTTPException) as exc:
            require_money_enabled(operation)
        assert exc.value.status_code == 503


def test_all_existing_service_money_paths_fail_before_mutation(
    project, db, client_user, freelancer_user
):
    inv, milestone, escrow = project
    calls = [
        lambda: escrow_service.fund_escrow(db, inv.id),
        lambda: escrow_service.release_milestone_payment(db, milestone.id),
        lambda: escrow_service.refund_escrow(db, inv.id, 100),
        lambda: wallet_service.lock_funds_for_project(db, client_user.id, 100, inv.id),
        lambda: wallet_service.release_to_freelancer(
            db, client_user.id, freelancer_user.id, 100, inv.id
        ),
        lambda: wallet_service.refund_to_client(db, client_user.id, 100, inv.id),
        lambda: webhook_service.handle_payment_captured(db, {}),
        lambda: webhook_service.handle_refund_processed(db, {}),
    ]
    for call in calls:
        with pytest.raises(HTTPException) as exc:
            call()
        assert exc.value.status_code == 503
    db.refresh(escrow)
    assert escrow.status == EscrowStatus.created
    assert db.query(WalletTransaction).count() == 0


def test_auto_approval_no_state_change_while_money_disabled(project, db):
    from app.services.milestone_service import check_and_apply_auto_approval

    milestone = project[1]
    check_and_apply_auto_approval(db, milestone)
    db.refresh(milestone)
    assert milestone.status == MilestoneStatus.submitted
    assert milestone.approved_at is None


@pytest.mark.parametrize("failure", ["missing_config", "missing_sdk", "sdk_error"])
def test_T40_missing_provider_never_creates_mock(
    security_client, signer, project, db, monkeypatch, failure
):
    monkeypatch.setattr(settings, "LIVE_MONEY_ENABLED", True)
    monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVED", True)
    monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVAL_REF", "TEST ONLY")
    if failure != "missing_config":
        monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_fixture")
        monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "test-only")
    if failure == "missing_sdk":
        monkeypatch.setitem(sys.modules, "razorpay", None)
    if failure == "sdk_error":

        def broken(**kw):
            raise RuntimeError("cannot start")

        monkeypatch.setitem(sys.modules, "razorpay", SimpleNamespace(Client=broken))
    r = security_client.post(
        "/api/v1/payments/create-order",
        headers=signer(),
        json={"invoice_id": str(project[0].id), "amount": 100},
    )
    assert r.status_code == 503
    assert db.query(Payment).count() == 0
    assert project[2].status == EscrowStatus.created


@pytest.fixture
def order(security_client, signer, project, payment_provider, db):
    project[1].status = MilestoneStatus.pending
    db.commit()
    r = security_client.post(
        "/api/v1/payments/create-order",
        headers=signer(),
        json={"invoice_id": str(project[0].id), "amount": 100},
    )
    assert r.status_code == 200
    data = r.json()["data"]
    order_id = data["razorpay_order_id"]
    body = {
        "payment_id": data["payment_id"],
        "razorpay_order_id": order_id,
        "razorpay_payment_id": "pay_" + order_id,
    }
    body["razorpay_signature"] = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(),
        f"{order_id}|pay_{order_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return body


@pytest.mark.parametrize(
    "attack",
    [
        "signature",
        "legacy_mock",
        "not_captured",
        "wrong_amount",
        "wrong_currency",
        "wrong_order",
    ],
)
def test_T40_fake_capture_fails_without_funding(
    security_client, signer, order, payment_provider, project, db, attack
):
    payment = db.get(Payment, uuid.UUID(order["payment_id"]))
    if attack == "signature":
        order["razorpay_signature"] = "anything"
    elif attack == "legacy_mock":
        payment.notes = "Mock order — Razorpay not configured"
        db.commit()
    else:
        original = payment_provider.payment.fetch
        changes = {
            "not_captured": {"status": "authorized", "captured": False},
            "wrong_amount": {"amount": 1},
            "wrong_currency": {"currency": "USD"},
            "wrong_order": {"order_id": "other"},
        }[attack]
        payment_provider.payment.fetch = lambda pid: {**original(pid), **changes}
    assert (
        security_client.post(
            "/api/v1/payments/verify", headers=signer(), json=order
        ).status_code
        == 400
    )
    db.refresh(payment)
    db.refresh(project[2])
    assert payment.status == PaymentStatus.pending
    assert project[2].status == EscrowStatus.created
    assert db.query(WalletTransaction).count() == 0


def test_legitimate_provider_capture_and_idempotent_callback(
    security_client, signer, order, db, project
):
    project[1].status = MilestoneStatus.pending
    db.commit()
    first = security_client.post(
        "/api/v1/payments/verify", headers=signer(), json=order
    )
    assert first.status_code == 200 and first.json()["data"]["status"] == "captured"
    assert (
        security_client.post(
            "/api/v1/payments/verify", headers=signer(), json=order
        ).status_code
        == 200
    )
    db.refresh(project[2])
    assert project[2].status == EscrowStatus.funded


def test_checkout_is_bound_to_owner_and_order(
    security_client, signer, order, freelancer_user
):
    assert (
        security_client.post(
            "/api/v1/payments/verify",
            headers=signer(sub=freelancer_user.clerk_id),
            json=order,
        ).status_code
        == 403
    )
    order["razorpay_order_id"] = "another_order"
    assert (
        security_client.post(
            "/api/v1/payments/verify", headers=signer(), json=order
        ).status_code
        == 400
    )


def test_signed_webhook_cannot_capture_when_money_disabled(
    security_client, signer, order, monkeypatch, db
):
    monkeypatch.setattr(settings, "LIVE_MONEY_ENABLED", False)
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "test-webhook-secret")
    raw = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "order_id": order["razorpay_order_id"],
                        "id": order["razorpay_payment_id"],
                        "amount": 10000,
                        "currency": "INR",
                        "status": "captured",
                        "captured": True,
                    }
                }
            },
        }
    ).encode()
    sig = hmac.new(b"test-webhook-secret", raw, hashlib.sha256).hexdigest()
    r = security_client.post(
        "/payments/webhook", content=raw, headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt-disabled"}
    )
    assert r.status_code == 200
    from app.services.payment_inbox import run_once
    from app.models import PaymentInbox
    assert run_once(db)
    assert db.query(PaymentInbox).one().status == "pending"
    assert (
        db.get(Payment, uuid.UUID(order["payment_id"])).status == PaymentStatus.pending
    )


def test_admin_account_change_requires_mfa_and_records_actor(
    security_client, signer, admin_user, client_user, db
):
    url = f"/api/v1/users/{client_user.id}"
    weak = signer(sub=admin_user.clerk_id, changes={"fva": [0, -1]})
    assert (
        security_client.put(url, headers=weak, json={"is_active": False}).status_code
        == 403
    )
    assert client_user.is_active
    strong = signer(sub=admin_user.clerk_id)
    assert (
        security_client.put(url, headers=strong, json={"is_active": False}).status_code
        == 200
    )
    event = db.query(SecurityEvent).one()
    assert event.actor == str(admin_user.id) and event.target_id == str(client_user.id)
    assert event.action == "admin.account_update"
    assert security_client.get("/api/v1/users/me", headers=signer()).status_code == 403
    assert security_client.get("/api/v1/admin/logs", headers=strong).status_code == 200
    for body in ({"role": "admin"}, {"is_onboarded": False}, {"is_active": None}):
        assert security_client.put(url, headers=strong, json=body).status_code == 422


def test_bootstrap_unique_event_rolls_back_role_change(
    db, client_user, freelancer_user, monkeypatch
):
    monkeypatch.setattr(settings, "ADMIN_BOOTSTRAP_ENABLED", True)
    args = dict(
        clerk_id=client_user.clerk_id,
        confirmation=client_user.clerk_id,
        reason="approved ticket TEST-1",
        operator="operator",
    )
    bootstrap_admin(db, **args)
    # Simulate an operator revoking the initial admin later. Bootstrap must not reopen.
    client_user.role = UserRole.client
    db.commit()
    with pytest.raises(ValueError, match="already recorded"):
        bootstrap_admin(
            db,
            **{
                **args,
                "clerk_id": freelancer_user.clerk_id,
                "confirmation": freelancer_user.clerk_id,
            },
        )
    db.refresh(freelancer_user)
    assert freelancer_user.role == UserRole.freelancer
    assert db.query(SecurityEvent).count() == 1


def test_money_switch_cannot_partially_resolve_or_terminate(
    db, project, client_user, admin_user
):
    from app.services.dispute_service import resolve_dispute
    from app.services.invoice_service import terminate_invoice
    from app.schemas.dispute import DisputeResolve

    inv, milestone, escrow = project
    inv.status = InvoiceStatus.in_progress
    dispute = Dispute(
        milestone_id=milestone.id,
        raised_by_id=client_user.id,
        reason="Test dispute",
        status=DisputeStatus.open,
    )
    db.add(dispute)
    db.commit()
    for decision in (DisputeStatus.resolved_refund, DisputeStatus.resolved_release):
        with pytest.raises(HTTPException) as exc:
            resolve_dispute(
                db,
                dispute.id,
                DisputeResolve(status=decision, admin_notes="test"),
                actor=Actor(admin_user.id),
            )
        assert exc.value.status_code == 503
    with pytest.raises(HTTPException) as exc:
        terminate_invoice(db, inv.id, actor=Actor(client_user.id))
    assert exc.value.status_code == 409
    db.refresh(milestone)
    db.refresh(dispute)
    db.refresh(inv)
    assert milestone.status == MilestoneStatus.submitted
    assert dispute.status == DisputeStatus.open
    assert inv.status == InvoiceStatus.in_progress


def test_future_payout_has_no_public_route_and_gate_defaults_off(security_client):
    from app.core.config import Settings

    assert Settings.model_fields["LIVE_MONEY_ENABLED"].default is False
    assert Settings.model_fields["PAYMENT_OPERATING_MODEL_APPROVED"].default is False
    from app.main import app

    assert not any("payout" in path for path in app.openapi()["paths"])


@pytest.mark.parametrize("keys", [[], [{}] * 33, [{"kty": "oct", "kid": "bad"}]])
def test_jwks_shape_and_size_limits(monkeypatch, keys):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, maximum):
            return json.dumps({"keys": keys}).encode()

    monkeypatch.setattr(
        security.urllib.request,
        "build_opener",
        lambda *a: SimpleNamespace(open=lambda *a, **kw: Response()),
    )
    with pytest.raises(ValueError):
        security._fetch_jwks("https://trusted.clerk.example/.well-known/jwks.json")


def test_disabled_connected_user_cannot_receive_broadcast(
    security_client, signer, project, client_user, freelancer_user, db
):
    client_token = signer()["Authorization"].split()[1]
    freelancer_token = signer(sub=freelancer_user.clerk_id)["Authorization"].split()[1]
    url = f"/api/v1/ws/chat/{project[0].id}"
    with authenticated_socket(security_client,url,client_token) as client_ws:
        with authenticated_socket(security_client,url,freelancer_token) as freelancer_ws:
            client_user.is_active = False
            db.commit()
            freelancer_ws.send_json({"content": "private project update"})
            assert freelancer_ws.receive_json()["content"] == "private project update"
            with pytest.raises(WebSocketDisconnect) as exc:
                client_ws.receive_json()
            assert exc.value.code == 4003


def test_non_ascii_forged_signatures_fail_cleanly(security_client, signer, order, db):
    order["razorpay_signature"] = "é" * 64
    assert (
        security_client.post(
            "/api/v1/payments/verify", headers=signer(), json=order
        ).status_code
        == 400
    )
    assert (
        db.get(Payment, uuid.UUID(order["payment_id"])).status == PaymentStatus.pending
    )
    assert not webhook_service.verify_razorpay_signature(b"{}", "test-secret", "é" * 64)


def test_admin_factor_age_includes_time_since_token_issued(
    security_client, signer, admin_user
):
    # Even an otherwise valid long-lived token cannot preserve a stale step-up forever.
    headers = signer(
        sub=admin_user.clerk_id, changes={"iat": int(time.time()) - 3600, "fva": [0, 0]}
    )
    assert (
        security_client.get("/api/v1/admin/stats", headers=headers).status_code == 403
    )


@pytest.mark.parametrize("failure", ["config", "sdk"])
def test_internal_money_stays_blocked_without_provider(
    project, db, client_user, freelancer_user, monkeypatch, failure
):
    monkeypatch.setattr(settings, "LIVE_MONEY_ENABLED", True)
    monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVED", True)
    monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVAL_REF", "TEST ONLY")
    if failure == "sdk":
        monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_fixture")
        monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "test-only-secret")
        monkeypatch.setitem(sys.modules, "razorpay", None)
    with pytest.raises(HTTPException) as exc:
        wallet_service.release_to_freelancer(
            db, client_user.id, freelancer_user.id, 100, project[0].id
        )
    assert exc.value.status_code == 503
    from app.services.milestone_service import check_and_apply_auto_approval

    check_and_apply_auto_approval(db, project[1])
    db.refresh(project[1])
    assert project[1].status == MilestoneStatus.submitted
    assert db.query(Wallet).count() == 0


def test_expired_connected_token_is_closed_for_reauthentication(
    security_client, signer, project, monkeypatch
):
    token = signer()["Authorization"].split()[1]
    with authenticated_socket(security_client, f"/api/v1/ws/chat/{project[0].id}", token) as ws:
        # Advance the verifier's clock past this real signed token's expiration.
        now = time.time()
        monkeypatch.setattr(security.time, "time", lambda: now + 120)
        ws.send_json({"content": "must require a new token"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4001
