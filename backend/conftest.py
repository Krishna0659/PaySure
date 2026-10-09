"""Test-owned identities and provider doubles; production verification has no bypass.

The `client` fixture overrides the claims dependency for business tests only.
`security_client` has no authentication override and exercises the real verifier.
"""

import os
import uuid
from types import SimpleNamespace

# Import-time DB configuration is local and cannot pick up a developer production URL.
from tests.db_support import test_database_url, migrate

os.environ["DATABASE_URL"] = test_database_url().render_as_string(hide_password=False)
os.environ["SECRET_KEY"] = "test-suite-only-unused-secret"
os.environ["DEBUG"] = "false"
os.environ["EMAIL_PROVIDER"] = ""  # Tests must never deliver real email.
os.environ["LIVE_MONEY_ENABLED"] = "false"
os.environ["PAYMENT_OPERATING_MODEL_APPROVED"] = "false"

import pytest
from fastapi import Depends, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.core import security
from app.core.config import settings
from app.core.limiter import limiter
from app.models.user import User, UserRole


@pytest.fixture(scope="session")
def migrated_engine():
    url = test_database_url()
    engine = create_engine(url)
    # Refuse to erase or run business tests over any existing application records.
    try:
        migrate(url)
        with engine.connect() as conn:
            for table in Base.metadata.sorted_tables:
                if conn.execute(
                    text(f'SELECT EXISTS (SELECT 1 FROM "{table.name}")')
                ).scalar():
                    raise RuntimeError(
                        f"Test database is not empty: {table.name}; no data was deleted"
                    )
    except Exception:
        engine.dispose()
        raise
    yield engine
    engine.dispose()


@pytest.fixture
def db(migrated_engine):
    # Service commits release savepoints, never the test's outer transaction.
    # PostgreSQL types, constraints and migration-created columns remain in force.
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def session_db(db):
    return db


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch):
    monkeypatch.setattr(limiter, "enabled", False)
    monkeypatch.setattr(settings, "SHARED_RATE_LIMITS", False)
    monkeypatch.setattr(settings, "LIVE_MONEY_ENABLED", False)
    monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVED", False)
    monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVAL_REF", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "")
    monkeypatch.setattr(settings, "ADMIN_BOOTSTRAP_ENABLED", False)
    security._JWKS_CACHE.clear()
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()
    security._JWKS_CACHE.clear()


@pytest.fixture
def security_client(db):
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app, raise_server_exceptions=False) as http:
        yield http


@pytest.fixture
def client(security_client):
    def fixture_claims(credentials=Depends(security.bearer_scheme)):
        identities = {
            f"fixture-{name}": name for name in ("client", "freelancer", "admin")
        }
        if not credentials or credentials.credentials not in identities:
            raise HTTPException(401, "Not authenticated")
        name = identities[credentials.credentials]
        return {
            "sub": f"test_clerk_{name}",
            "v": 2,
            "fva": [0, 0],
            "iat": int(time.time()),
        }

    app.dependency_overrides[security.get_auth_claims] = fixture_claims
    return security_client


def make_user(
    db,
    email,
    role,
    full_name="Test User",
    password=None,
    clerk_id=None,
    is_onboarded=True,
    is_active=True,
    is_verified=True,
):
    user = User(
        id=uuid.uuid4(),
        clerk_id=clerk_id or f"user_{uuid.uuid4().hex}",
        full_name=full_name,
        email=email,
        role=role,
        hashed_password=None,
        is_onboarded=is_onboarded,
        is_active=is_active,
        is_verified=is_verified,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def freelancer_user(db):
    return make_user(
        db,
        "freelancer@example.com",
        UserRole.freelancer,
        clerk_id="test_clerk_freelancer",
    )


@pytest.fixture
def client_user(db):
    return make_user(
        db, "client@example.com", UserRole.client, clerk_id="test_clerk_client"
    )


@pytest.fixture
def admin_user(db):
    return make_user(
        db, "admin@example.com", UserRole.admin, clerk_id="test_clerk_admin"
    )


@pytest.fixture
def freelancer_headers(freelancer_user):
    return {"Authorization": "Bearer fixture-freelancer"}


@pytest.fixture
def client_headers(client_user):
    return {"Authorization": "Bearer fixture-client"}


@pytest.fixture
def admin_headers(admin_user):
    return {"Authorization": "Bearer fixture-admin"}


@pytest.fixture
def as_freelancer(client, freelancer_headers):
    return client, freelancer_headers


@pytest.fixture
def as_client_user(client, client_headers):
    return client, client_headers


@pytest.fixture
def as_admin(client, admin_headers):
    return client, admin_headers


@pytest.fixture
def no_auth(client):
    return client


@pytest.fixture
def freelancer_data():
    return {"email": "freelancer@example.com", "role": "freelancer"}


@pytest.fixture
def client_data():
    return {"email": "client@example.com", "role": "client"}


@pytest.fixture
def admin_data():
    return {"email": "admin@example.com", "role": "admin"}


@pytest.fixture
def freelancer_id(freelancer_user):
    return str(freelancer_user.id)


@pytest.fixture
def client_user_id(client_user):
    return str(client_user.id)


@pytest.fixture
def admin_user_id(admin_user):
    return str(admin_user.id)


@pytest.fixture
def payment_provider(monkeypatch):
    """Explicit opt-in for business tests. SDK transport double exists ONLY here."""
    from app.services import payment_service

    monkeypatch.setattr(settings, "LIVE_MONEY_ENABLED", True)
    monkeypatch.setattr(settings, "PAYMENT_OPERATING_MODEL_APPROVED", True)
    monkeypatch.setattr(
        settings, "PAYMENT_OPERATING_MODEL_APPROVAL_REF", "TEST FIXTURE ONLY"
    )
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_fixture")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "test-only-payment-secret")
    orders = {}

    def create(payload):
        key = f"order_fixture_{uuid.uuid4().hex}"
        orders[key] = {**payload, "id": key}
        return orders[key]

    def fetch(payment_id):
        order_id = payment_id.removeprefix("pay_")
        return {
            **orders[order_id],
            "id": payment_id,
            "order_id": order_id,
            "status": "captured",
            "captured": True,
        }

    provider = SimpleNamespace(
        order=SimpleNamespace(create=create), payment=SimpleNamespace(fetch=fetch)
    )
    # Patch SDK construction, preserving application configuration and money gates.
    import sys

    monkeypatch.setitem(
        sys.modules, "razorpay", SimpleNamespace(Client=lambda **kw: provider)
    )
    return provider


import time
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt


@pytest.fixture(scope="session")
def rsa_keys():
    keys = []
    for kid in ("trusted", "rotated", "attacker"):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        public = key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(
            serialization.load_pem_public_key(public), as_dict=True
        )
        public_jwk.update(kid=kid, use="sig", alg="RS256")
        keys.append((private, public_jwk))
    return keys


@pytest.fixture
def signer(monkeypatch, rsa_keys):
    monkeypatch.setattr(settings, "CLERK_ISSUER", "https://trusted.clerk.example")
    monkeypatch.setattr(
        settings,
        "CLERK_JWKS_URL",
        "https://trusted.clerk.example/.well-known/jwks.json",
    )
    monkeypatch.setattr(settings, "CLERK_AUTHORIZED_PARTIES", "https://paysure.example")
    monkeypatch.setattr(settings, "CLERK_AUDIENCE", "")
    fetched = []

    def fetch(url):
        fetched.append(url)
        return {"trusted": rsa_keys[0][1]}

    monkeypatch.setattr(security, "_fetch_jwks", fetch)

    def sign(
        *, sub="test_clerk_client", changes=None, omit=(), key=0, algorithm="RS256"
    ):
        now = int(time.time())
        claims = {
            "sub": sub,
            "iss": settings.CLERK_ISSUER,
            "iat": now,
            "nbf": now - 1,
            "exp": now + 60,
            "sid": "sess_test",
            "v": 2,
            "azp": "https://paysure.example",
            "fva": [0, 0],
        }
        claims.update(changes or {})
        for name in omit:
            claims.pop(name, None)
        token = jwt.encode(
            claims,
            (
                rsa_keys[key][0]
                if algorithm == "RS256"
                else "test-only-hmac-key-at-least-32-bytes"
            ),
            algorithm=algorithm,
            headers={"kid": rsa_keys[key][1]["kid"]},
        )
        return {"Authorization": "Bearer " + token}

    sign.fetched = fetched
    return sign
