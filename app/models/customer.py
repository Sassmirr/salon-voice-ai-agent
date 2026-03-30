from sqlalchemy import Column, String, DateTime, Index
from datetime import datetime
from app.config.database import Base
import uuid


class Customer(Base):
    __tablename__ = "customers"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))

    # Primary identity — unique, indexed for fast lookup
    phone_number = Column(String, unique=True, nullable=False, index=True)

    # Optional — updated when the customer provides their name
    name = Column(String, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Explicit composite index (phone_number is already indexed via column flag,
    # but this makes it visible and easy to extend later)
    __table_args__ = (
        Index("idx_customer_phone", "phone_number"),
    )

    def __repr__(self):
        return f"<Customer {self.phone_number} ({self.name or 'unnamed'})>"
