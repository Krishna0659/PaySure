from sqlalchemy import String, Integer, BigInteger
from sqlalchemy.orm import Mapped,mapped_column
from app.db.base import Base
class RateBucket(Base):
    __tablename__='rate_buckets'
    key:Mapped[str]=mapped_column(String(180),primary_key=True)
    count:Mapped[int]=mapped_column(Integer,nullable=False)
    expires_at:Mapped[int]=mapped_column(BigInteger,nullable=False,index=True)
