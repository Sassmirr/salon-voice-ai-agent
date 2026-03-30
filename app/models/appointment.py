from sqlalchemy import Column, String, Date, Time, DateTime
from datetime import datetime
from app.config.database import Base
import uuid


class Appointment(Base):
    __tablename__ = "appointments"

    # Slot capacity is managed by is_slot_available() per-service, not by DB constraint

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))

    name = Column(String, nullable=False)
    phone_number = Column(String, nullable=False)

    service = Column(String, nullable=False)

    date = Column(Date, nullable=False)
    time = Column(Time, nullable=False)

    status = Column(String, default="booked")

    created_at = Column(DateTime, default=datetime.utcnow)