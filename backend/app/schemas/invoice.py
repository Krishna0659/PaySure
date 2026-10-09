from app.core.amounts import Amount, INR
import uuid
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from app.models.invoice import InvoiceStatus
from app.schemas.command import CommandModel
from app.schemas.milestone import MilestoneResponse


class InvoiceBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    total_amount: Amount
    currency: INR = "INR"
    due_date: datetime | None = None


class InvoiceCreate(CommandModel, InvoiceBase):
    # Client is selected only when a freelancer proposes a new invoice.
    client_id: uuid.UUID | None = None
    public_summary: str | None = Field(default=None, max_length=2000)


class InvoiceUpdate(CommandModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    due_date: datetime | None = None
    public_summary: str | None = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def non_null_title(cls, value):
        if value is None or not value.strip():
            raise ValueError("title must not be null or blank")
        return value


class AssignFreelancer(CommandModel):
    freelancer_id: uuid.UUID


class InvoiceResponse(InvoiceBase):
    id: uuid.UUID
    invoice_number: str
    status: InvoiceStatus
    freelancer_id: uuid.UUID | None
    client_id: uuid.UUID | None
    created_by_id: uuid.UUID | None
    public_summary: str | None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class InvoiceDetailResponse(InvoiceResponse):
    milestones: list[MilestoneResponse] = Field(default_factory=list)


class MarketplaceResponse(BaseModel):
    # Deliberate allowlist: never serialize a private invoice into a public route.
    id: uuid.UUID
    title: str
    public_summary: str | None
    total_amount: float
    currency: str
    due_date: datetime | None
    model_config = {"from_attributes": True}

class ProjectMilestone(CommandModel):
    title: str=Field(min_length=1,max_length=255)
    description: str | None=Field(default=None,max_length=20000)
    amount: Amount
    due_date: datetime | None=None

class ProjectCreate(InvoiceCreate):
    milestones: list[ProjectMilestone]=Field(min_length=1,max_length=100)
