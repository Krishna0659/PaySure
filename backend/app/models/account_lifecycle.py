import uuid
from datetime import datetime
from sqlalchemy import String,Text,BigInteger,Integer,DateTime,ForeignKey,UniqueConstraint,CheckConstraint,text
from sqlalchemy.dialects.postgresql import UUID,JSONB
from sqlalchemy.orm import Mapped,mapped_column
from app.db.base import Base

class ClosureRequest(Base):
    __tablename__='closure_requests'
    id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    user_id:Mapped[uuid.UUID]=mapped_column(ForeignKey('users.id'),nullable=False,unique=True)
    status:Mapped[str]=mapped_column(String(30),nullable=False)
    blockers:Mapped[list]=mapped_column(JSONB,nullable=False)
    requested_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    eligible_after:Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    completed_at:Mapped[datetime | None]=mapped_column(DateTime(timezone=True))
    policy_reference:Mapped[str | None]=mapped_column(String(255))

class CommercialTerms(Base):
    __tablename__='commercial_terms'
    id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    invoice_id:Mapped[uuid.UUID]=mapped_column(ForeignKey('invoices.id'),nullable=False)
    version:Mapped[int]=mapped_column(Integer,nullable=False)
    gross_paise:Mapped[int]=mapped_column(BigInteger,nullable=False)
    platform_fee_paise:Mapped[int]=mapped_column(BigInteger,nullable=False)
    withholding_paise:Mapped[int | None]=mapped_column(BigInteger)
    net_before_withholding_paise:Mapped[int]=mapped_column(BigInteger,nullable=False)
    tax_policy_reference:Mapped[str]=mapped_column(String(255),nullable=False)
    document_reference:Mapped[str]=mapped_column(String(100),nullable=False,unique=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    __table_args__=(UniqueConstraint('invoice_id','version',name='uq_commercial_terms_version'),CheckConstraint('gross_paise>0 AND platform_fee_paise>=0 AND net_before_withholding_paise=gross_paise-platform_fee_paise',name='commercial_conservation'))
