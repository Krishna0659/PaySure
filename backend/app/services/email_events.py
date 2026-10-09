"""Signed SendGrid delivery evidence; never substitutes for an in-app read."""

import base64, json, uuid, hashlib
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from app.core.config import settings
from app.models import NotificationOutbox, EmailEvent
from app.core.policy import atomic_command


@atomic_command
def accept(db, body, timestamp, signature):
    if not settings.SENDGRID_WEBHOOK_PUBLIC_KEY:
        raise HTTPException(503, "Signed email events not configured")
    try:
        if not timestamp or len(timestamp) > 20 or not timestamp.isdigit():
            raise ValueError()
        key = serialization.load_der_public_key(
            base64.b64decode(settings.SENDGRID_WEBHOOK_PUBLIC_KEY, validate=True)
        )
        if not isinstance(key, ec.EllipticCurvePublicKey):
            raise ValueError()
        key.verify(
            base64.b64decode(signature, validate=True),
            timestamp.encode() + body,
            ec.ECDSA(hashes.SHA256()),
        )
        events = json.loads(body)
        if not isinstance(events, list) or len(events) > 1000:
            raise ValueError()
    except Exception:
        raise HTTPException(400, "Invalid email event signature or payload") from None
    count = 0
    for event in events:
        if not isinstance(event, dict):
            raise HTTPException(400, "Invalid email event")
        event_id = event.get("sg_event_id")
        reference = event.get("sg_message_id", "").split(".")[0]
        if not isinstance(event_id, str) or not 1 <= len(event_id) <= 255:
            raise HTTPException(400, "Event identity required")
        kind = event.get("event")
        if kind not in ("delivered", "bounce", "dropped", "deferred"):
            continue
        # Provider reference arrives after the mail send transaction. A very fast
        # event receives 503 and is retried instead of being silently discarded.
        item = (
            db.query(NotificationOutbox)
            .filter_by(provider_reference=reference)
            .with_for_update()
            .one_or_none()
        )
        if item is None:
            raise HTTPException(503, "Notification reference awaiting reconciliation")
        digest = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()
        existing = db.get(EmailEvent, event_id)
        if existing:
            if existing.body_hash != digest:
                raise HTTPException(409, "Email event ID conflict")
            continue
        db.add(
            EmailEvent(
                id=event_id, notification_id=item.id, kind=kind, body_hash=digest
            )
        )
        # Preserve all evidence and do not let a delayed acceptance overwrite a bounce.
        if kind in ("bounce", "dropped"):
            item.status = "bounced"
            item.last_error = "Provider reported delivery failure"
        elif kind == "delivered" and item.status != "bounced":
            item.status = "delivered"
        count += 1
    return {"accepted": count}
