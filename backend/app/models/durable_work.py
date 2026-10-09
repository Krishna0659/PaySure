import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, Integer, ForeignKey, text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class AgreementPolicy(Base):
    __tablename__='agreement_policies'
    invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('invoices.id'),primary_key=True)
    version: Mapped[str]=mapped_column(String(40),nullable=False)
    terms: Mapped[dict]=mapped_column(JSONB,nullable=False)
    client_accepted_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    freelancer_accepted_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))

class NotificationOutbox(Base):
    __tablename__='notification_outbox'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    operation_key: Mapped[str]=mapped_column(String(220),nullable=False,unique=True)
    invoice_id: Mapped[uuid.UUID | None]=mapped_column(ForeignKey('invoices.id'))
    recipient_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),nullable=False,index=True)
    payload: Mapped[dict]=mapped_column(JSONB,nullable=False)
    status: Mapped[str]=mapped_column(String(30),nullable=False,server_default='queued')
    attempts: Mapped[int]=mapped_column(Integer,nullable=False,server_default='0')
    available_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    lease_until: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    provider_reference: Mapped[str | None]=mapped_column(String(255))
    accepted_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))

class DurableJob(Base):
    __tablename__='durable_jobs'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    operation_key: Mapped[str]=mapped_column(String(220),nullable=False,unique=True)
    kind: Mapped[str]=mapped_column(String(40),nullable=False)
    payload: Mapped[dict]=mapped_column(JSONB,nullable=False)
    status: Mapped[str]=mapped_column(String(30),nullable=False,server_default='pending')
    attempts: Mapped[int]=mapped_column(Integer,nullable=False,server_default='0')
    available_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    lease_until: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None]=mapped_column(Text)
