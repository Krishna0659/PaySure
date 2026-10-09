import uuid
from datetime import datetime
from pydantic import BaseModel, Field, model_validator
from app.schemas.command import CommandModel


class AmendmentCreate(CommandModel):
    # No change in currency, total, milestone amounts or participants in this milestone.
    description: str | None = None
    due_date: datetime | None = None

    @model_validator(mode="after")
    def not_empty(self):
        if not self.model_fields_set:
            raise ValueError("At least one proposed term is required")
        return self


class AmendmentResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    proposed_by_id: uuid.UUID
    decided_by_id: uuid.UUID | None
    changes: dict
    status: str
    created_at: datetime
    decided_at: datetime | None
    model_config = {"from_attributes": True}
