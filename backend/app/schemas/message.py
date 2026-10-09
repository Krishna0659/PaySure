from app.schemas.command import CommandModel
import uuid
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from urllib.parse import urlsplit


class MessageCreate(CommandModel):
    invoice_id: uuid.UUID
    content: str = Field(min_length=1,max_length=8000)
    file_url: str | None = Field(default=None,max_length=2048)
    file_name: str | None = Field(default=None,max_length=255)

    @field_validator('file_url')
    @classmethod
    def safe_url(cls,value):
        if value is not None:
            url=urlsplit(value)
            if url.scheme!='https' or not url.hostname or url.username or url.password:
                raise ValueError('Attachment links must use HTTPS without embedded credentials')
        return value


class MessageResponse(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    sender_id: uuid.UUID
    sender_name: str | None = None
    sender_role: str | None = None
    content: str
    file_url: str | None
    file_name: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
