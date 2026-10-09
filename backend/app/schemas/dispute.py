from app.schemas.command import CommandModel
import uuid
from datetime import datetime
from pydantic import BaseModel, Field
from typing import Literal
from app.models.dispute import DisputeStatus


# ─── Raise a Dispute (client raises against a milestone) ────
class DisputeCreate(CommandModel):
    milestone_id: uuid.UUID
    reason: str = Field(min_length=1, max_length=500)
    description: str | None = None


# ─── Admin resolves the dispute ─────────────────────────────
class DisputeResolve(CommandModel):
    status: Literal[DisputeStatus.resolved_release, DisputeStatus.resolved_refund, DisputeStatus.resolved]
    admin_notes: str | None = Field(default=None, max_length=10000)
    release_paise: int | None = Field(default=None, strict=True, ge=0, le=100000000)
    refund_paise: int | None = Field(default=None, strict=True, ge=0, le=100000000)
    evidence_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


# ─── Update ─────────────────────────────────────────────────
class DisputeResponse(BaseModel):
    id: uuid.UUID
    milestone_id: uuid.UUID
    raised_by_id: uuid.UUID
    reason: str
    description: str | None
    status: DisputeStatus
    admin_notes: str | None
    resolved_by_id: uuid.UUID | None
    resolved_at: datetime | None
    evidence_deadline: datetime | None = None
    decision_deadline: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
