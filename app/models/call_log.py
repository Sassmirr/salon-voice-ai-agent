from sqlalchemy import Column, Integer, String, DateTime, Text
from datetime import datetime
from app.config.database import Base

class CallLog(Base):
    __tablename__ = "call_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    phone = Column(String(20))
    timestamp = Column(DateTime, default=datetime.utcnow)
    duration = Column(Integer)
    intent = Column(String(100))
    status = Column(String(50))
    transcript = Column(Text)
