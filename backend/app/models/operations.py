from datetime import datetime
from sqlalchemy import String, Boolean, DateTime, Text, text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class MoneyControl(Base):
    __tablename__ = "money_controls"
    key: Mapped[str] = mapped_column(String(30), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)


from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import UUID
import uuid


class EmailEvent(Base):
    __tablename__ = "email_events"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    notification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("notification_outbox.id"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    body_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
