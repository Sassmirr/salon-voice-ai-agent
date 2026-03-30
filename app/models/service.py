from sqlalchemy import Column, String, Integer
from app.config.database import Base
import uuid


class Service(Base):
    __tablename__ = "services"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))

    name = Column(String, unique=True, nullable=False)

    duration_minutes = Column(Integer, nullable=False)

    price = Column(Integer, nullable=False)

    capacity_per_slot = Column(Integer, nullable=False)

    gender = Column(String, nullable=False, default="unisex")  # "unisex", "male", "female"