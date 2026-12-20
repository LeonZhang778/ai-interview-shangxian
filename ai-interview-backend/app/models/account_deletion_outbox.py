"""Short-lived delivery data; deliberately independent of the deleted user."""
from sqlalchemy import Column, DateTime, Integer, String, Uuid, func, text

from .base import BaseModel


class AccountDeletionOutbox(BaseModel):
    __tablename__ = "account_deletion_outbox"

    id = Column(Uuid, primary_key=True)
    email = Column(String(255), nullable=False)
    attempts = Column(Integer, nullable=False, server_default="0")
    next_attempt_at = Column(DateTime(timezone=True), nullable=False, index=True, server_default=func.now())
    expires_at = Column(
        DateTime(timezone=True), nullable=False, index=True,
        server_default=text("now() + interval '24 hours'"),
    )
