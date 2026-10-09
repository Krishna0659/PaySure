"""Clerk session verification. No application-level test identities or token bypasses."""

import json
import threading
import time
import urllib.request
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import InvalidTokenError as JWTError
import bcrypt
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db


def hash_password(password: str) -> str:
    """New bcrypt hashes reject >72 bytes instead of silently truncating."""
    raw = password.encode("utf-8")
    if len(raw) > 72 or b"\x00" in raw:
        raise ValueError("Password must be at most 72 UTF-8 bytes and contain no NUL")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Preserve Passlib bcrypt's historical 72-byte truncation for stored hashes."""
    try:
        raw = plain_password.encode("utf-8")
        if b"\x00" in raw:
            return False
        return bcrypt.checkpw(raw[:72], hashed_password.encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("JWKS redirects are not permitted")


# One bounded cache for the configured trust domain, never keyed by token input.
_JWKS_CACHE: dict = {}
_JWKS_LOCK = threading.Lock()
_MAX_JWKS_BYTES = 65536


def _invalid_token():
    return HTTPException(
        401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"}
    )


def _trust_configuration():
    issuer = settings.CLERK_ISSUER
    url = settings.CLERK_JWKS_URL
    parsed = urlsplit(issuer)
    parties = [
        p.strip() for p in settings.CLERK_AUTHORIZED_PARTIES.split(",") if p.strip()
    ]
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("",)
        or url != issuer + "/.well-known/jwks.json"
        or not parties
    ):
        raise HTTPException(503, "Clerk authentication is not configured")
    return issuer, url, parties


def _fetch_jwks(url: str) -> dict:
    # Fixed, configured URL, no redirects and a bounded response/read timeout.
    opener = urllib.request.build_opener(_NoRedirect())
    with opener.open(urllib.request.Request(url), timeout=5) as response:
        raw = response.read(_MAX_JWKS_BYTES + 1)
    if len(raw) > _MAX_JWKS_BYTES:
        raise ValueError("JWKS response too large")
    data = json.loads(raw)
    keys = data.get("keys")
    if not isinstance(keys, list) or not 1 <= len(keys) <= 32:
        raise ValueError("Invalid JWKS")
    valid = {}
    for key in keys:
        if (
            isinstance(key, dict)
            and key.get("kty") == "RSA"
            and key.get("use", "sig") == "sig"
            and key.get("alg", "RS256") == "RS256"
            and isinstance(key.get("kid"), str)
            and key["kid"]
            and isinstance(key.get("n"), str)
            and isinstance(key.get("e"), str)
            and "d" not in key
        ):
            if key["kid"] in valid:
                raise ValueError("Duplicate JWKS key ID")
            valid[key["kid"]] = key
    if not valid:
        raise ValueError("No signing keys")
    return valid


def get_jwks_key(kid: str) -> dict:
    _, url, _ = _trust_configuration()
    with _JWKS_LOCK:
        now = time.monotonic()
        if _JWKS_CACHE.get("url") != url:
            _JWKS_CACHE.clear()
            _JWKS_CACHE.update(url=url, keys={}, expires=0, refresh_after=0)
        cache = _JWKS_CACHE
        if now < cache["expires"] and kid in cache["keys"]:
            return cache["keys"][kid]
        # Unknown kids can trigger one refresh per cooldown, not one per request.
        if now >= cache["refresh_after"]:
            cache["refresh_after"] = now + settings.CLERK_JWKS_REFRESH_SECONDS
            try:
                keys = _fetch_jwks(url)
            except Exception as exc:
                raise HTTPException(
                    503, "Authentication keys temporarily unavailable"
                ) from exc
            cache.update(keys=keys, expires=now + settings.CLERK_JWKS_TTL_SECONDS)
        if now >= cache["expires"]:
            raise HTTPException(503, "Authentication keys temporarily unavailable")
        if kid not in cache["keys"]:
            raise _invalid_token()
        return cache["keys"][kid]


def decode_clerk_token(token: str) -> dict:
    try:
        if len(token) > 16384:
            raise JWTError("Token too large")
        header = jwt.get_unverified_header(token)
        if (
            header.get("alg") != "RS256"
            or header.get("typ") != "JWT"
            or header.get("crit")
            or not isinstance(header.get("kid"), str)
            or not 1 <= len(header["kid"]) <= 256
        ):
            raise JWTError("Unsupported token header")
        issuer, _, parties = _trust_configuration()
        # This comparison only rejects; unverified input never selects a key URL.
        if jwt.decode(token, options={"verify_signature": False}).get("iss") != issuer:
            raise JWTError("Untrusted issuer")
        payload = jwt.decode(
            token,
            jwt.PyJWK.from_dict(get_jwks_key(header["kid"]), algorithm="RS256").key,
            algorithms=["RS256"],
            issuer=issuer,
            audience=settings.CLERK_AUDIENCE or None,
            options={
                "require": ["sub", "iss", "exp", "nbf", "iat"]
                + (["aud"] if settings.CLERK_AUDIENCE else []),
                "verify_aud": True,
            },
            leeway=0,
        )
        # This service deliberately accepts only browser session v2 tokens.
        if (
            type(payload.get("v")) is not int
            or payload["v"] != 2
            or not isinstance(payload.get("sid"), str)
            or not payload["sid"].strip()
            or not isinstance(payload["sub"], str)
            or not 1 <= len(payload["sub"].strip()) <= 255
            or payload.get("azp") not in parties
        ):
            raise JWTError("Invalid session claims")
        for claim in ("exp", "nbf", "iat"):
            if type(payload[claim]) is not int:
                raise JWTError("Invalid time claim")
        now = time.time()
        if (
            payload["iat"] > now
            or payload["nbf"] > now
            or payload["exp"] <= now
            or payload["exp"] <= payload["iat"]
        ):
            raise JWTError("Invalid token time window")
        return payload
    except HTTPException:
        raise
    except (JWTError, ValueError, TypeError, KeyError):
        raise _invalid_token()


bearer_scheme = HTTPBearer(auto_error=False)


def get_auth_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    if not credentials or credentials.scheme.lower() != "bearer":
        raise _invalid_token()
    return decode_clerk_token(credentials.credentials)


def ensure_active(user):
    if user is None or not user.is_active:
        raise HTTPException(403, "User account is inactive or unavailable")
    return user


def resolve_identity(db: Session, payload: dict, *, provision: bool = False):
    from app.services.user_service import get_user_by_clerk_id, get_user_by_email
    from app.models.user import User, UserRole

    user = get_user_by_clerk_id(db, payload["sub"])
    if user:
        # Check disabled status before any metadata write. DB roles are authoritative.
        ensure_active(user)
        if user.role == UserRole.admin:
            require_recent_mfa(payload, user)
        return user
    if not provision:
        raise _invalid_token()
    metadata = payload.get("public_metadata") or payload.get("publicMetadata") or {}
    if not isinstance(metadata, dict):
        raise _invalid_token()
    email = (
        payload.get("email")
        or metadata.get("email")
        or f'{payload["sub"]}@clerk-managed.com'
    )
    existing = get_user_by_email(db, email)
    if existing:
        ensure_active(existing)
        # Email possession is not proof of ownership of the existing Clerk identity.
        raise HTTPException(
            409, "Identity conflict; account linking requires verified recovery"
        )
    user = User(
        clerk_id=payload["sub"],
        email=email,
        full_name=payload.get("name") or "Clerk User",
        role=UserRole.client,
        is_active=True,
        is_verified=False,
        is_onboarded=False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Identity conflict; retry authentication")
    db.refresh(user)
    return ensure_active(user)


def get_current_user(payload=Depends(get_auth_claims), db: Session = Depends(get_db)):
    return resolve_identity(db, payload)


def require_recent_mfa(payload: dict, user):
    age = payload.get("fva")
    issued_at = payload.get("iat")
    if type(issued_at) is not int:
        raise HTTPException(403, "Recent first and second factor verification required")
    elapsed_minutes = max(0, (time.time() - issued_at) / 60)
    if (
        payload.get("sub") != user.clerk_id
        or payload.get("v") != 2
        or "act" in payload
        or not isinstance(age, list)
        or len(age) != 2
        or any(
            type(a) is not int
            or not 0 <= a
            or a + elapsed_minutes > settings.ADMIN_MAX_FACTOR_AGE_MINUTES
            for a in age
        )
    ):
        raise HTTPException(403, "Recent first and second factor verification required")


def require_role(*roles):
    def role_checker(
        current_user=Depends(get_current_user), payload=Depends(get_auth_claims)
    ):
        ensure_active(current_user)
        if current_user.role.value not in roles:
            raise HTTPException(403, "Access restricted")
        if current_user.role.value == "admin":
            require_recent_mfa(payload, current_user)
        return current_user

    return role_checker
