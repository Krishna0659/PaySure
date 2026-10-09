"""Database-backed quotas survive API worker changes. No token-derived identity."""

from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app.core.config import settings
from app.core.quotas import consume
from app.db.session import SessionLocal


def charge(identity, limit):
    with SessionLocal() as db:
        try:
            consume(db, identity, limit=limit)
        except HTTPException:
            db.commit()  # Rejected requests also consume the shared window.
            raise
        db.commit()


def identity_quota(user_id):
    if settings.SHARED_RATE_LIMITS:
        charge(f"http-user:{user_id}", settings.HTTP_IDENTITY_LIMIT)


class HttpControls:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        if settings.SHARED_RATE_LIMITS and scope.get("path") not in (
            "/health",
            "/ready",
        ):
            try:
                client = scope.get("client") or ("unknown", 0)
                await run_in_threadpool(
                    charge, f"connection:{client[0]}", settings.HTTP_IP_LIMIT
                )
            except Exception as exc:
                if kind == "websocket":
                    await send({"type": "websocket.close", "code": 1013})
                    return
                code = exc.status_code if isinstance(exc, HTTPException) else 503
                response = JSONResponse(
                    {
                        "success": False,
                        "message": (
                            "Request limit exceeded"
                            if code == 429
                            else "Request controls unavailable"
                        ),
                    },
                    status_code=code,
                    headers={"Retry-After": "60"},
                )
                return await response(scope, receive, send)

        async def secure_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"no-referrer"),
                        (
                            b"permissions-policy",
                            b"camera=(), microphone=(), geolocation=()",
                        ),
                        (b"cache-control", b"no-store"),
                        (
                            b"content-security-policy",
                            b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
                        ),
                    ]
                )
                if settings.APP_ENV == "production":
                    headers.append(
                        (
                            b"strict-transport-security",
                            b"max-age=31536000; includeSubDomains",
                        )
                    )
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, secure_send)
