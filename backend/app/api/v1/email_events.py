from fastapi import APIRouter, Request, Depends, HTTPException
from app.db.session import get_db
from app.services.email_events import accept

router = APIRouter()


@router.post("/webhooks/sendgrid")
async def events(request: Request, db=Depends(get_db)):
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 262144:
            raise HTTPException(413, "Email event batch too large")
    return accept(
        db,
        bytes(body),
        request.headers.get("X-Twilio-Email-Event-Webhook-Timestamp", ""),
        request.headers.get("X-Twilio-Email-Event-Webhook-Signature", ""),
    )
