"""Golden vectors from Passlib 1.7.4 + bcrypt 4.0.1, generated on 2026-10-07.

Synthetic passwords, fixed public salt, cost 4 ONLY for regression fixtures.
No legacy hashing dependency or compatibility install is needed to run these.
"""

import pytest
from pydantic import ValidationError
from app.core.security import hash_password, verify_password
from app.schemas.user import UserCreate
from app.services.user_service import create_user

VECTORS = [
    (
        "Existing-Password-123",
        "$2b$04$abcdefghijklmnopqrstuuobbpTMF5kzjgPI72tPTTICAxbCQ9jx6",
    ),
    ("पुराना-पासवर्ड", "$2b$04$abcdefghijklmnopqrstuupu6e8x58.RXqiD8i6PQUFWhrNJB5na2"),
    ("x" * 80, "$2b$04$abcdefghijklmnopqrstuubzadhGtS2zEF.gu0yd0opP6cVzb.e0i"),
    ("é" * 40, "$2b$04$abcdefghijklmnopqrstuuKiIlCeXB6chNXkLyAo8C7XcLPzh6zUe"),
]


@pytest.mark.parametrize("password,stored", VECTORS)
@pytest.mark.parametrize("prefix", ["$2a$", "$2b$", "$2y$"])
def test_supported_existing_hashes(password, stored, prefix):
    stored = prefix + stored[4:]
    assert verify_password(password, stored)
    assert not verify_password("wrong-" + password, stored)


def test_new_hash_and_legacy_service(db):
    data = UserCreate(
        full_name="Legacy fixture",
        email="legacy@example.com",
        password="a-safe-new-password",
        role="client",
    )
    user = create_user(db, data)
    assert user.hashed_password.startswith("$2b$12$")
    assert verify_password(data.password, user.hashed_password)
    assert not verify_password("incorrect", user.hashed_password)


@pytest.mark.parametrize("password", ["x" * 73, "é" * 37, "has\x00nul"])
def test_new_password_rejects_truncation_and_nul(password):
    with pytest.raises(ValueError):
        hash_password(password)
    with pytest.raises(ValidationError, match="password"):
        UserCreate(full_name="Fixture", email="fixture@example.com", password=password)


@pytest.mark.parametrize("stored", ["bad-hash", "$2b$broken", "é"])
def test_bad_stored_hash_fails_closed(stored):
    assert not verify_password("candidate", stored)
