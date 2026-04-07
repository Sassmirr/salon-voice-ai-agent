import sys
import os

# Add the project root to sys.path
sys.path.append(os.getcwd())

from datetime import date, time
from app.services.appointment_service import create_appointment, get_user_appointments
from app.config.database import SessionLocal
from app.models.appointment import Appointment

def test_duplicate_prevention():
    print("Testing duplicate booking prevention...")
    
    phone = "+1111111111"
    appt_date = date.today()
    appt_time = time(10, 0)
    
    data = {
        "name": "Test User",
        "phone_number": phone,
        "service": "haircut",
        "date": appt_date,
        "time": appt_time,
        "status": "booked"
    }
    
    # 1. Create first appointment
    try:
        print("Creating first appointment...")
        appt1 = create_appointment(data)
        print(f"First appointment created: ID {appt1['id']}")
    except Exception as e:
        print(f"❌ First appointment creation failed: {e}")
        return

    # 2. Try creating duplicate
    try:
        print("Attempting to create duplicate (same phone/date/time)...")
        create_appointment(data)
        print("❌ ERROR: Duplicate appointment was allowed!")
    except ValueError as e:
        print(f"✅ Success: Duplicate rejected with message: '{e}'")
    except Exception as e:
        print(f"❓ Unexpected exception type: {type(e).__name__}: {e}")

    # Cleanup
    db = SessionLocal()
    try:
        db.query(Appointment).filter(Appointment.phone_number == phone).delete()
        db.commit()
        print("Cleanup done.")
    finally:
        db.close()

if __name__ == "__main__":
    test_duplicate_prevention()
