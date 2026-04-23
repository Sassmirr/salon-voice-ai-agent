from sqlalchemy import Column, String, Integer, DateTime
from datetime import datetime
from app.config.database import Base

class Manager(Base):
    __tablename__ = "managers"

    id = Column(String, primary_key=True) # This will be the Firebase UID
    name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    email = Column(String, nullable=True)
    age = Column(Integer, nullable=True)
    address = Column(String, nullable=True)
    salon_address = Column(String, nullable=True)
    salon_name = Column(String, nullable=True)
    
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
