"""Private practice answers. Never part of the original interview message stream."""
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from .base import BaseModel


class PracticeAttempt(BaseModel):
    __tablename__ = 'practice_attempts'
    __table_args__ = (
        UniqueConstraint('user_id', 'source_message_id', 'idempotency_key', name='uq_practice_submission'),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    interview_id = Column(Integer, ForeignKey('interviews.id', ondelete='CASCADE'), nullable=False)
    source_message_id = Column(Integer, ForeignKey('interview_messages.id', ondelete='CASCADE'), nullable=False, index=True)
    source_digest = Column(String(64), nullable=False)
    report_version = Column(String(64), nullable=False)
    idempotency_key = Column(String(64), nullable=False)
    answer = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, server_default='accepted')
    generation = Column(Integer, nullable=False, server_default='0')
    deadline_at = Column(DateTime(timezone=True))
    retry_at = Column(DateTime(timezone=True))
    error_code = Column(String(24))
    evaluation = Column(JSONB)
