import uuid
from datetime import datetime
from sqlalchemy import String, Text, BigInteger, DateTime, ForeignKey, CheckConstraint, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class Beneficiary(Base):
    __tablename__='beneficiaries'
    user_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),primary_key=True)
    account_reference: Mapped[str]=mapped_column(String(255),nullable=False,unique=True)
    provider_scope: Mapped[str]=mapped_column(String(255),nullable=False)
    status: Mapped[str]=mapped_column(String(30),nullable=False)
    hold_until: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    verified_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)

class SettlementIntent(Base):
    __tablename__='settlement_intents'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('invoices.id'),nullable=False,index=True)
    payment_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('payments.id'),nullable=False)
    user_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),nullable=False)
    kind: Mapped[str]=mapped_column(String(16),nullable=False)
    amount_paise: Mapped[int]=mapped_column(BigInteger,nullable=False)
    operation_key: Mapped[str]=mapped_column(String(220),nullable=False,unique=True)
    fingerprint: Mapped[str]=mapped_column(String(64),nullable=False)
    provider_scope: Mapped[str]=mapped_column(String(255),nullable=False)
    beneficiary_reference: Mapped[str | None]=mapped_column(String(255))
    status: Mapped[str]=mapped_column(String(30),nullable=False,server_default='reserved')
    bank_status: Mapped[str]=mapped_column(String(30),nullable=False,server_default='unverified')
    provider_reference: Mapped[str | None]=mapped_column(String(255))
    reversal_paise: Mapped[int]=mapped_column(BigInteger,nullable=False,server_default='0')
    last_error: Mapped[str | None]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    __table_args__=(CheckConstraint("kind IN ('transfer','refund') AND amount_paise>0 AND amount_paise<=100000000 AND reversal_paise>=0 AND reversal_paise<=amount_paise",name='settlement_intent_terms'),UniqueConstraint('provider_scope','provider_reference',name='uq_settlement_provider_reference'))

class ReconciliationIssue(Base):
    __tablename__='reconciliation_issues'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    operation_key: Mapped[str]=mapped_column(String(220),nullable=False,unique=True)
    reference: Mapped[str]=mapped_column(String(255),nullable=False)
    category: Mapped[str]=mapped_column(String(60),nullable=False)
    status: Mapped[str]=mapped_column(String(30),nullable=False,server_default='open')
    detail: Mapped[str]=mapped_column(Text,nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))

class RiskHold(Base):
    __tablename__='risk_holds'
    id: Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    user_id: Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),nullable=False,index=True)
    reason: Mapped[str]=mapped_column(String(255),nullable=False)
    operation_key: Mapped[str]=mapped_column(String(220),nullable=False,unique=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
