from app.core.policy import get_actor
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.security import get_current_user
from app.schemas.wallet import WalletResponse, WalletTransactionResponse
from app.services.wallet_service import (
    get_wallet,
    get_wallet_transactions,
)
from app.utils.response import success_response
from app.core.limiter import limiter

router = APIRouter(prefix="/wallet", tags=["Wallet"])


@router.get("")
def get_my_wallet(
    db: Session = Depends(get_db),
    actor=Depends(get_actor),
):
    """Returns the current user's wallet balance and escrow balance."""
    wallet = get_wallet(db, actor.user_id, actor=actor)
    return success_response(data=WalletResponse.model_validate(wallet))


@router.get("/transactions")
def list_transactions(
    db: Session = Depends(get_db),
    actor=Depends(get_actor),
):
    """Returns the current user's wallet transaction history."""
    txns = get_wallet_transactions(db, actor.user_id, actor=actor)
    return success_response(
        data=[WalletTransactionResponse.model_validate(t) for t in txns]
    )

@router.get('/accounting')
def accounting(db:Session=Depends(get_db),actor=Depends(get_actor)):
    from app.services.financial_view import user_view
    return success_response(user_view(db,actor=actor))
