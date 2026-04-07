from sqlalchemy import Column, String, Date, Time, DateTime, UniqueConstraint
from datetime import datetime
from app.config.database import Base
import uuid


class Appointment(Base):
    __tablename__ = "appointments"

    # DB-level guard: no two booked appointments for the same person at the same time
    __table_args__ = (
        UniqueConstraint(
            'phone_number', 'date', 'time',
            name='uq_phone_date_time_booked',
            sqlite_on_conflict='IGNORE'  # SQLite-specific: silently skip duplicates
        ),
    )

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))

    name = Column(String, nullable=False)
    phone_number = Column(String, nullable=False)

    service = Column(String, nullable=False)

    date = Column(Date, nullable=False)
    time = Column(Time, nullable=False)

    status = Column(String, default="booked")

    customer_id = Column(String, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)