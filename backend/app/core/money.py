"""Fail-closed operational gate shared by HTTP, webhooks and background services."""

import importlib
from fastapi import HTTPException
from app.core.config import settings


def require_money_configuration(operation: str) -> None:
    if not (
        settings.LIVE_MONEY_ENABLED
        and settings.PAYMENT_OPERATING_MODEL_APPROVED
        and settings.PAYMENT_OPERATING_MODEL_APPROVAL_REF.strip()
    ):
        raise HTTPException(503, f"Money operations disabled: {operation}")
    if (
        not settings.RAZORPAY_KEY_ID.startswith(("rzp_test_", "rzp_live_"))
        or not settings.RAZORPAY_KEY_SECRET
        or settings.RAZORPAY_KEY_SECRET.startswith("your_")
    ):
        raise HTTPException(503, "Razorpay is not configured; payments disabled")
    try:
        importlib.import_module("razorpay")
    except Exception as exc:
        raise HTTPException(
            503, "Razorpay dependency unavailable; payments disabled"
        ) from exc


def require_money_enabled(operation: str, db=None) -> None:
    require_money_configuration(operation)
    from app.services.operations import check_money_control

    if db is not None:
        check_money_control(db)
    elif settings.OPERATIONS_GATE_REQUIRED:
        from app.db.session import SessionLocal

        with SessionLocal() as session:
            check_money_control(session)


def money_operations_enabled() -> bool:
    """Background/read paths must not approve work when settlement is disabled."""
    try:
        require_money_enabled("automatic release")
        return True
    except HTTPException:
        return False
