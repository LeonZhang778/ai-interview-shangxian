"""File cleanup intents survive deletion of the resume and even its owner."""
from sqlalchemy import Column, DateTime, Integer, String, Uuid, func

from .base import BaseModel


class ResumeFileCleanup(BaseModel):
    __tablename__ = "resume_file_cleanup"

    id = Column(Uuid, primary_key=True)
    owner_id = Column(Integer, nullable=False)
    filename = Column(String(255), nullable=False)
    attempts = Column(Integer, nullable=False, server_default="0")
    next_attempt_at = Column(DateTime(timezone=True), nullable=False, index=True, server_default=func.now())
