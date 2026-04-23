from app.config.database import SessionLocal
from app.models.service import Service


def get_all_services():
    db = SessionLocal()
    try:
        return db.query(Service).all()
    finally:
        db.close()


def get_service_by_name(name: str):
    db = SessionLocal()
    try:
        return db.query(Service).filter(
            Service.name.ilike(name.strip())
        ).first()
    finally:
        db.close()