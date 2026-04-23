from sqlalchemy import Column, String, Boolean, DateTime, JSON
from datetime import datetime
import uuid
from app.config.database import Base

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    type = Column(String, nullable=False)  # appointment_created, appointment_cancelled, appointment_updated
    message = Column(String, nullable=False)
    data = Column(JSON, nullable=True)
    read = Column(Boolean, default=False)
    source = Column(String, nullable=False)  # voice, dashboard
    timestamp = Column(DateTime, default=datetime.utcnow)
