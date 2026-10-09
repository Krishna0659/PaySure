from datetime import datetime, timezone
from fastapi import HTTPException
from app.core.money import require_money_enabled
from app.core.policy import actor_user
from app.models import (
    Wallet,
    WalletTransaction,
    WalletTransactionType,
    WalletTransactionStatus,
    UserRole,
)


def _wallet(db, user_id):
    if not db.info.get("project_command_depth"):
        raise RuntimeError(
            "Wallet writes require an authorized project command transaction"
        )
    wallet = (
        db.query(Wallet).filter(Wallet.user_id == user_id).with_for_update().first()
    )
    if wallet is None:
        wallet = Wallet(user_id=user_id, balance=0, escrow_balance=0, currency="INR")
        db.add(wallet)
        db.flush()
    return wallet


def _entry(db, wallet, invoice, kind, amount, description):
    db.add(
        WalletTransaction(
            wallet_id=wallet.id,
            invoice_id=invoice.id,
            transaction_type=kind,
            amount=amount,
            currency=invoice.currency,
            description=description,
            status=WalletTransactionStatus.completed,
        )
    )
    wallet.updated_at = datetime.now(timezone.utc)


def _credit_captured_escrow(db, invoice, amount, payment):
    from app.services.accounting import post
    from app.core.amounts import paise
    value = paise(amount)
    post(db, f"capture:{payment.provider_scope}:{payment.razorpay_payment_id}", str(invoice.id), [
        ("clearing:razorpay", "clearing", -value),
        (f"escrow:{invoice.id}", "escrow", value),
    ])


def _lock_project_funds(db, invoice):
    from app.core.config import settings
    if not settings.REUSABLE_BALANCES_APPROVED:
        raise HTTPException(409, "Reusable wallet funding is not approved")
    from app.services.accounting import post
    from app.core.amounts import paise
    value = paise(invoice.total_amount)
    post(db, f"wallet-fund:{invoice.id}", str(invoice.id), [
        (f"entitlement:{invoice.client_id}", "entitlement", -value),
        (f"escrow:{invoice.id}", "escrow", value),
    ])


def _release_project_funds(db, invoice, milestone):
    from app.services.accounting import post
    from app.core.amounts import paise
    value = paise(milestone.amount)
    post(db, f"release:{milestone.id}", str(invoice.id), [
        (f"escrow:{invoice.id}", "escrow", -value),
        (f"entitlement:{invoice.freelancer_id}", "entitlement", value),
    ])


def _refund_project_funds(db, invoice, amount, *, operation_key):
    from app.services.accounting import post
    from app.core.amounts import paise
    value = paise(amount)
    post(db, operation_key, str(invoice.id), [
        (f"escrow:{invoice.id}", "escrow", -value),
        (f"refund:{invoice.id}", "refund", value),
    ])


def _authorize_wallet(db, user_id, actor):
    user = actor_user(db, actor)
    if user.id != user_id and user.role != UserRole.admin:
        raise HTTPException(403, "Not authorized for this wallet")


def get_wallet(db, user_id, *, actor=None):
    _authorize_wallet(db, user_id, actor)
    from app.services.accounting import balance, project_balance
    from app.core.amounts import rupees
    from app.models import Invoice
    wallet = db.query(Wallet).filter(Wallet.user_id == user_id).first()
    invoices = db.query(Invoice.id).filter(Invoice.client_id == user_id).all()
    # Detached read model: never overwrite or silently trust legacy cached balances.
    return Wallet(id=wallet.id if wallet else None, user_id=user_id,
        balance=rupees(balance(db, f"entitlement:{user_id}")),
        escrow_balance=rupees(sum(project_balance(db, i.id) for i in invoices)),
        currency="INR", created_at=wallet.created_at if wallet else None,
        updated_at=wallet.updated_at if wallet else None)


def get_wallet_transactions(db, user_id, limit=50, *, actor=None):
    _authorize_wallet(db, user_id, actor)
    return (
        db.query(WalletTransaction)
        .join(Wallet)
        .filter(Wallet.user_id == user_id)
        .order_by(WalletTransaction.created_at.desc())
        .limit(limit)
        .all()
    )


# Retired entry points fail closed even for alternate endpoints/old workers.
# Mutations must go through the resource-bound funding/release/dispute commands.
def get_or_create_wallet(db, user_id, *, actor=None):
    raise HTTPException(409, "Implicit wallet provisioning is disabled")


def lock_funds_for_project(db, user_id, amount, invoice_id, *, actor=None):
    require_money_enabled("wallet funding", db=db)
    raise HTTPException(403, "Use the authorized invoice funding command")


def release_to_freelancer(
    db,
    client_user_id,
    freelancer_user_id,
    amount,
    invoice_id,
    milestone_title="",
    *,
    actor=None,
):
    require_money_enabled("release", db=db)
    raise HTTPException(403, "Use the authorized milestone release command")


def refund_to_client(db, client_user_id, amount, invoice_id, reason="", *, actor=None):
    require_money_enabled("refund", db=db)
    raise HTTPException(403, "Use the authorized dispute decision command")
