"""Email is delivered by the durable notification worker, never inline."""
from app.services.durable_work import send_email


def get_email_service():
    raise RuntimeError("Use the transactional notification outbox")
