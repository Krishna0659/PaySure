from app.core.amounts import Amount, INR
import uuid
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from app.models.milestone import MilestoneStatus
from app.schemas.command import CommandModel


class MilestoneBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    order: int = Field(default=1, ge=1)
    amount: Amount
    due_date: datetime | None = None


class MilestoneCreate(CommandModel, MilestoneBase):
    invoice_id: uuid.UUID


class MilestoneUpdate(CommandModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    due_date: datetime | None = None

    @field_validator("title")
    @classmethod
    def non_null_title(cls, value):
        if value is None or not value.strip():
            raise ValueError("title must not be null or blank")
        return value


class MilestoneSubmit(CommandModel):
    notes: str | None = Field(default=None, max_length=20000)


class RejectBody(CommandModel):
    feedback: str | None = Field(default=None, max_length=20000)


class DisputeBody(CommandModel):
    reason: str = Field(
        default="Client requested milestone review", min_length=1, max_length=2000
    )
    description: str | None = Field(default=None, max_length=20000)


class MilestoneResponse(MilestoneBase):
    id: uuid.UUID
    invoice_id: uuid.UUID
    status: MilestoneStatus
    submission_notes: str | None = None
    submitted_at: datetime | None
    approved_at: datetime | None
    released_at: datetime | None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}
