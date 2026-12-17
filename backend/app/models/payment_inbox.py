import uuid
from datetime import datetime
from sqlalchemy import Index, String, Text, DateTime, Integer, LargeBinary, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class PaymentInbox(Base):
    __tablename__ = 'payment_inbox'
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scope: Mapped[str] = mapped_column(String(255), nullable=False)
    event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    body_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_body: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    signature: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, server_default='pending')
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text('now()'))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text('now()'))
    __table_args__ = (UniqueConstraint('scope','event_id',name='uq_payment_inbox_event'),
                      Index("ix_inbox_active_claim", "scope", "created_at", "id",
                            postgresql_where=text("status IN ('pending','processing')")))
