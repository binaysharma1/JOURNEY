from datetime import datetime

from sqlalchemy import DateTime
from sqlmodel import Field, SQLModel


class RateLimitBucket(SQLModel, table=True):
    __tablename__ = "rate_limit_buckets"

    scope_hash: str = Field(primary_key=True, max_length=64)
    attempts: int = Field(default=0)
    reset_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)
