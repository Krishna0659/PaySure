import uuid
from datetime import datetime
from sqlalchemy import String, Text, Integer, BigInteger, DateTime, ForeignKey, CheckConstraint, text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class ProjectEvent(Base):
    __tablename__='project_events'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('invoices.id'),nullable=False,index=True)
    milestone_id: Mapped[uuid.UUID | None]=mapped_column(ForeignKey('milestones.id'))
    actor_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),nullable=False)
    kind: Mapped[str]=mapped_column(String(40),nullable=False)
    payload: Mapped[dict]=mapped_column(JSONB,nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))

class SettlementDecision(Base):
    __tablename__='settlement_decisions'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('invoices.id'),nullable=False,index=True)
    milestone_id: Mapped[uuid.UUID | None]=mapped_column(ForeignKey('milestones.id'),unique=True)
    dispute_id: Mapped[uuid.UUID | None]=mapped_column(ForeignKey('disputes.id'),unique=True)
    adjudicator_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),nullable=False)
    reason: Mapped[str]=mapped_column(Text,nullable=False)
    evidence_ids: Mapped[list]=mapped_column(JSONB,nullable=False)
    release_paise: Mapped[int]=mapped_column(BigInteger,nullable=False)
    refund_paise: Mapped[int]=mapped_column(BigInteger,nullable=False)
    operation_key: Mapped[str]=mapped_column(String(220),nullable=False,unique=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    __table_args__=(CheckConstraint('release_paise>=0 AND refund_paise>=0 AND release_paise+refund_paise>0',name='decision_amounts'),)

class ExitRequest(Base):
    __tablename__='exit_requests'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('invoices.id'),nullable=False,index=True)
    proposer_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),nullable=False)
    terms: Mapped[dict]=mapped_column(JSONB,nullable=False)
    fingerprint: Mapped[str]=mapped_column(String(64),nullable=False)
    status: Mapped[str]=mapped_column(String(16),nullable=False,server_default='pending')
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
