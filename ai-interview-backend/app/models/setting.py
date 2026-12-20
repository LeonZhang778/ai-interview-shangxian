from sqlalchemy import Column, Identity, Integer, String, Text, UniqueConstraint
from .base import BaseModel


class SystemSetting(BaseModel):
    __tablename__ = "system_settings"
    __table_args__ = (UniqueConstraint("key", name="system_settings_key_key"),)

    id = Column(Integer, Identity(), primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    value = Column(Text, nullable=True)
    description = Column(String(255), nullable=True)
