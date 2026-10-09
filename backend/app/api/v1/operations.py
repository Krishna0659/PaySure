from fastapi import APIRouter, Depends
from pydantic import Field, StrictBool
from app.schemas.command import CommandModel
from app.core.policy import get_actor, require_admin
from app.db.session import get_db
from app.services import operations
from app.utils.response import success_response

router = APIRouter(prefix="/admin/operations", tags=["Incident operations"])


class MoneyCommand(CommandModel):
    enabled: StrictBool
    reason: str = Field(min_length=10, max_length=2000)


@router.post("/money")
def money(data: MoneyCommand, db=Depends(get_db), actor=Depends(get_actor)):
    return success_response(
        operations.set_money_control(db, data.enabled, data.reason, actor=actor)
    )


@router.get("/metrics")
def metrics(db=Depends(get_db), actor=Depends(get_actor)):
    require_admin(db, actor)
    return success_response(operations.metrics(db))
