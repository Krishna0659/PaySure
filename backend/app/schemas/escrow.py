from app.core.amounts import Amount, INR
from app.schemas.command import CommandModel
import uuid
from datetime import datetime
from pydantic import BaseModel, computed_field
from app.models.escrow import EscrowStatus


# ─── Create (internal — created when invoice is funded) ─────
class EscrowCreate(CommandModel):
    invoice_id: uuid.UUID
    total_amount: Amount
    currency: INR = "INR"


# ─── Update (internal — updated on release/refund) ──────────
class EscrowResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    total_amount: float
    released_amount: float
    refunded_amount: float
    currency: str
    status: EscrowStatus
    funded_at: datetime | None
    fully_released_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def remaining_amount(self) -> float:
        # Dynamically calculates how much is still locked in escrow
        return round(self.total_amount - self.released_amount - self.refunded_amount, 2)

    model_config = {"from_attributes": True}
