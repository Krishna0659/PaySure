"""Shared project authorization and state policy for HTTP and business commands.

Actor is an authenticated identity context, not a role supplied by a caller.
Roles/activation are reloaded from the database; admin contexts require recent MFA.
All project mutations lock the invoice first, including nested-resource commands.
"""

from dataclasses import dataclass
from functools import wraps
from typing import Mapping
from uuid import UUID
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.security import (
    get_auth_claims,
    get_current_user,
    ensure_active,
    require_recent_mfa,
)
from app.models import (
    User,
    UserRole,
    Invoice,
    Milestone,
    Escrow,
    Dispute,
    DisputeStatus,
    Payment,
    PaymentStatus,
)


@dataclass(frozen=True)
class Actor:
    user_id: UUID
    claims: Mapping | None = None


def get_actor(user=Depends(get_current_user), claims=Depends(get_auth_claims)):
    from app.core.http_controls import identity_quota
    identity_quota(user.id)
    return Actor(user.id, claims)


def actor_user(db: Session, actor: Actor, *, write=False):
    if not isinstance(actor, Actor):
        raise HTTPException(403, "An authenticated actor is required")
    user = db.query(User).filter(User.id == actor.user_id).populate_existing().first()
    ensure_active(user)
    if actor.claims is not None and actor.claims.get("sub") != user.clerk_id:
        raise HTTPException(403, "Identity context does not match account")
    if user.role == UserRole.admin:
        require_recent_mfa(dict(actor.claims or {}), user)
    elif write and not user.is_onboarded:
        raise HTTPException(403, "Complete onboarding before project actions")
    return user


def authorize(db, invoice, actor, permission="participant"):
    user = actor_user(db, actor, write=permission != "read")
    admin = user.role == UserRole.admin
    participant = user.id in (invoice.client_id, invoice.freelancer_id)
    allowed = {
        "read": participant or admin,
        "participant": participant,
        "client": user.role == UserRole.client and user.id == invoice.client_id,
        "freelancer": user.role == UserRole.freelancer
        and user.id == invoice.freelancer_id,
        "owner": participant and invoice.created_by_id == user.id,
        "admin": admin,
    }.get(permission, False)
    if not allowed:
        raise HTTPException(403, "Not authorized for this project action")
    return user


def require_admin(db, actor):
    user = actor_user(db, actor, write=True)
    if user.role != UserRole.admin:
        raise HTTPException(403, "Admin authorization required")
    return user


def invoice_for(db, invoice_id, actor, permission="read", *, lock=False):
    query = db.query(Invoice).filter(Invoice.id == invoice_id)
    if lock:
        query = query.with_for_update().populate_existing()
    invoice = query.first()
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    authorize(db, invoice, actor, permission)
    return invoice


def milestone_for(db, milestone_id, actor, permission="read", *, lock=False):
    invoice_id = (
        db.query(Milestone.invoice_id).filter(Milestone.id == milestone_id).scalar()
    )
    if invoice_id is None:
        raise HTTPException(404, "Milestone not found")
    invoice = invoice_for(db, invoice_id, actor, permission, lock=lock)
    milestone = (
        db.query(Milestone)
        .filter(Milestone.id == milestone_id)
        .populate_existing()
        .first()
    )
    return milestone, invoice


def escrow_for(db, escrow_id, actor, permission="read", *, lock=False):
    invoice_id = db.query(Escrow.invoice_id).filter(Escrow.id == escrow_id).scalar()
    if invoice_id is None:
        raise HTTPException(404, "Escrow not found")
    invoice_for(db, invoice_id, actor, permission, lock=lock)
    return db.query(Escrow).filter(Escrow.id == escrow_id).populate_existing().one()


def has_open_dispute(db, invoice_id):
    return (
        db.query(Dispute.id)
        .join(Milestone)
        .filter(
            Milestone.invoice_id == invoice_id,
            Dispute.status.in_([DisputeStatus.open, DisputeStatus.under_review]),
        )
        .first()
        is not None
    )


def require_active_project(db, invoice, milestone=None):
    if invoice.status not in ("in_progress", "disputed"):
        raise HTTPException(409, "Project is not active")
    if milestone is None and has_open_dispute(db, invoice.id):
        raise HTTPException(409, "Project has frozen allocations")
    if milestone is not None and db.query(Dispute.id).filter(Dispute.milestone_id==milestone.id,Dispute.status.in_([DisputeStatus.open,DisputeStatus.under_review])).first():
        raise HTTPException(409, "Milestone allocation is frozen")
    if not invoice.escrow or invoice.escrow.status not in ("funded", "partially_released", "disputed"):
        raise HTTPException(409, "Project escrow is not active")


def require_editable_terms(db, invoice):
    if invoice.status not in ("draft", "sent"):
        raise HTTPException(
            409, "Funded terms are binding; a mutually accepted amendment is required"
        )
    escrow = invoice.escrow
    if escrow and (
        escrow.status != "created"
        or db.query(Payment.id)
        .filter(Payment.escrow_id == escrow.id, Payment.status != PaymentStatus.failed)
        .first()
    ):
        raise HTTPException(
            409, "Terms are locked while a payment attempt or funding exists"
        )


# (from, to) pairs. No generic status-update command exists.
TRANSITIONS = {
    "invoice.send": {("draft", "sent")},
    "invoice.fund": {("sent", "funded"), ("sent", "in_progress")},
    "invoice.assign": {("funded", "in_progress")},
    "invoice.cancel": {("draft", "cancelled"), ("sent", "cancelled")},
    "invoice.dispute": {("in_progress", "disputed")},
    "invoice.resume": {("disputed", "in_progress")},
    "invoice.complete": {("in_progress", "completed")},
    "milestone.activate": {("pending", "in_progress")},
    "milestone.submit": {("in_progress", "submitted")},
    "milestone.approve": {("submitted", "approved")},
    "milestone.reject": {("submitted", "in_progress")},
    "milestone.dispute": {("submitted", "disputed"), ("approved", "disputed")},
    "milestone.resolve_release": {("disputed", "approved")},
    "milestone.resolve_refund": {("disputed", "refunded")},
    "milestone.release": {("approved", "released")},
    "dispute.review": {("open", "under_review")},
    "dispute.resolve": {
        ("under_review", "resolved_release"),
        ("under_review", "resolved_refund"),
    },
    "application.accept": {("pending", "accepted")},
    "application.reject": {("pending", "rejected")},
    "payment.capture": {("pending", "captured"), ("failed", "captured")},
    "payment.fail": {("pending", "failed")},
    "payment.refund": {("captured", "refunded")},
    "escrow.fund": {("created", "funded")},
    "escrow.dispute": {("funded", "disputed"), ("partially_released", "disputed")},
    "escrow.resume": {("disputed", "funded"), ("disputed", "partially_released")},
    "escrow.release": {
        (s, t)
        for s in ("funded", "partially_released")
        for t in ("partially_released", "fully_released")
    },
    "escrow.refund": {
        (s, t)
        for s in ("funded", "partially_released")
        for t in ("partially_released", "refunded")
    },
}


def transition(record, command, target):
    if (record.status, target) not in TRANSITIONS.get(command, set()):
        raise HTTPException(
            400, f"Invalid {command} transition from {record.status} to {target}"
        )
    record.status = target


def atomic_command(function):
    """Nested commands share one transaction; only the outer command commits.

    FastAPI authentication may already have opened the Session transaction.
    Roll back any rejected/failed command, including its nested mutations.
    """

    @wraps(function)
    def wrapped(db, *args, **kwargs):
        depth = db.info.get("project_command_depth", 0)
        db.info["project_command_depth"] = depth + 1
        from sqlalchemy.exc import DBAPIError
        import time
        try:
            for attempt in range(3):
                try:
                    result = function(db, *args, **kwargs)
                    if depth == 0:
                        db.commit()
                    else:
                        db.flush()
                    return result
                except DBAPIError as error:
                    code = getattr(error.orig, 'sqlstate', None) or getattr(error.orig, 'pgcode', None)
                    if code == '23505':
                        raise HTTPException(409, 'Conflicting unique business operation') from error
                    if depth or code not in ('40001', '40P01') or attempt == 2:
                        raise
                    db.rollback()
                    time.sleep(0.01 * (attempt + 1))
        except Exception as exc:
            if depth == 0:
                db.rollback()
                if function.__module__.rsplit(".", 1)[-1] in {
                    "payment_service", "provider_settlement", "settlement_service",
                    "escrow_service", "payment_inbox", "accounting",
                }:
                    import logging
                    import json
                    logging.getLogger("paysure.commands").warning(json.dumps({
                        "event": "financial_command_failed",
                        "command": function.__name__,
                        "category": "rejected" if isinstance(exc, HTTPException) else "error",
                    }))
            raise
        finally:
            db.info["project_command_depth"] = depth

    return wrapped
