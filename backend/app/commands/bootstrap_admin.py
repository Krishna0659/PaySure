"""One-time operator-only bootstrap. Never exposed as an HTTP endpoint."""

import argparse
import getpass
from sqlalchemy.exc import IntegrityError
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User, UserRole, SecurityEvent


def bootstrap_admin(
    db, *, clerk_id: str, confirmation: str, reason: str, operator: str
):
    if not settings.ADMIN_BOOTSTRAP_ENABLED:
        raise ValueError("Admin bootstrap is disabled")
    if confirmation != clerk_id or len(reason.strip()) < 10 or not operator.strip():
        raise ValueError(
            "Exact subject confirmation, operator and approval reference required"
        )
    if db.query(User).filter(User.role == UserRole.admin).first():
        raise ValueError(
            "An admin already exists; bootstrap is only for the first admin"
        )
    user = db.query(User).filter(User.clerk_id == clerk_id).with_for_update().first()
    if not user or not user.is_active or not user.is_onboarded:
        raise ValueError("Target must be an active onboarded Clerk user")
    event = SecurityEvent(
        event_key="admin.bootstrap",
        action="admin.bootstrap",
        actor=operator,
        target_id=str(user.id),
        reason=reason,
    )
    user.role = UserRole.admin
    db.add(event)
    try:
        db.commit()  # Role and audit record succeed or fail together.
    except IntegrityError as exc:
        db.rollback()
        raise ValueError(
            "Bootstrap already recorded; no privilege change applied"
        ) from exc
    return event.id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clerk-id", required=True)
    parser.add_argument("--confirm-clerk-id", required=True)
    parser.add_argument("--approval-reference", required=True)
    args = parser.parse_args()
    try:
        with SessionLocal() as db:
            event = bootstrap_admin(
                db,
                clerk_id=args.clerk_id,
                confirmation=args.confirm_clerk_id,
                reason=args.approval_reference,
                operator=getpass.getuser(),
            )
    except ValueError as exc:
        parser.error(str(exc))
    print(
        f"Admin bootstrap recorded as security event {event}. Disable ADMIN_BOOTSTRAP_ENABLED now."
    )


if __name__ == "__main__":
    main()
