from app.config.database import SessionLocal
from app.models.service import Service

services = [
    {"name": "haircut", "duration_minutes": 30, "price": 300, "capacity_per_slot": 3, "gender": "unisex"},
    {"name": "facial", "duration_minutes": 60, "price": 800, "capacity_per_slot": 1, "gender": "unisex"},
    {"name": "hair spa", "duration_minutes": 90, "price": 1200, "capacity_per_slot": 2, "gender": "unisex"},
]


def seed():
    db = SessionLocal()

    # Clear existing services and re-seed
    db.query(Service).delete()
    db.commit()

    for s in services:
        db.add(Service(**s))

    db.commit()
    db.close()
    print("✅ Services re-seeded with gender field")


if __name__ == "__main__":
    seed()