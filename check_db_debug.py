from app.config.database import SessionLocal
from app.models.service import Service
from app.models.appointment import Appointment

db = SessionLocal()
try:
    print("--- Services in DB ---")
    services = db.query(Service).all()
    for s in services:
        print(f"ID: {s.id}, Name: '{s.name}', Capacity: {s.capacity_per_slot}")

    print("\n--- Recent Appointments ---")
    appts = db.query(Appointment).order_by(Appointment.id.desc()).limit(5).all()
    for a in appts:
        print(f"ID: {a.id}, Name: {a.name}, Service: '{a.service}', Status: {a.status}, Date: {a.date}, Time: {a.time}")

finally:
    db.close()
