"""Immutable signed postings: positive = entitlement/asset, negative = clearing."""
import uuid
from datetime import datetime
from sqlalchemy import BigInteger, String, ForeignKey, DateTime, CheckConstraint, Text, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.db.base import Base

class JournalAccount(Base):
    __tablename__ = 'journal_accounts'
    key: Mapped[str] = mapped_column(String(180), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default='INR')
    __table_args__ = (CheckConstraint("currency = 'INR'", name='journal_account_inr'), CheckConstraint("kind IN ('escrow','entitlement','refund','reservation','clearing','loss','reserve')", name='journal_account_kind'))

class JournalOperation(Base):
    __tablename__ = 'journal_operations'
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    operation_key: Mapped[str] = mapped_column(String(220), unique=True, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    reference: Mapped[str] = mapped_column(String(220), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default='INR')
    created_xid: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text('txid_current()'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text('now()'))
    __table_args__ = (CheckConstraint("currency = 'INR'", name='journal_operation_inr'),)

class JournalPosting(Base):
    __tablename__ = 'journal_postings'
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    operation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('journal_operations.id'), nullable=False, index=True)
    account_key: Mapped[str] = mapped_column(ForeignKey('journal_accounts.key'), nullable=False, index=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    __table_args__ = (CheckConstraint('amount_paise <> 0 AND abs(amount_paise) <= 100000000', name='journal_posting_amount'),)

class LegacyQuarantine(Base):
    __tablename__ = 'legacy_money_quarantine'
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text('now()'))
