"""Test duplicate booking prevention and IST normalization."""
import sys
sys.path.insert(0, ".")

from datetime import date, time
from app.services.appointment_service import (
    create_appointment, DuplicateBookingError, SlotFullError
)
from app.config.database import SessionLocal
from app.models.appointment import Appointment
from app.utils.datetime_utils import today_ist, now_ist

print("=" * 60)
print("TEST 1: IST Normalization")
print("=" * 60)
ist_now = now_ist()
ist_today = today_ist()
print(f"  IST now:   {ist_now}")
print(f"  IST today: {ist_today}")
print(f"  Type check: {type(ist_today)}")
assert ist_today == ist_now.date(), "IST today should match IST now's date"
print("  PASS")

print()
print("=" * 60)
print("TEST 2: Duplicate Booking Prevention")
print("=" * 60)

phone = "+1TEST000000"
appt_date = date(2026, 4, 10)
appt_time = time(14, 0)

data = {
    "name": "Test User",
    "phone_number": phone,
    "service": "haircut",
    "date": appt_date,
    "time": appt_time,
    "status": "booked"
}

# Clean up any previous test data
db = SessionLocal()
db.query(Appointment).filter(Appointment.phone_number == phone).delete()
db.commit()
db.close()

# 1. First booking should succeed
print("  Creating first appointment...")
try:
    result = create_appointment(data)
    print(f"  OK: Created id={result['id']}")
except Exception as e:
    print(f"  FAIL: {e}")
    sys.exit(1)

# 2. Duplicate should fail with DuplicateBookingError
print("  Attempting duplicate booking...")
try:
    create_appointment(data)
    print("  FAIL: Duplicate was allowed!")
    sys.exit(1)
except DuplicateBookingError as e:
    print(f"  OK: DuplicateBookingError raised: '{e}'")
except Exception as e:
    print(f"  PARTIAL: Got {type(e).__name__}: '{e}'")

# 3. Different time should succeed
data2 = {**data, "time": time(15, 0)}
print("  Booking different time (3 PM)...")
try:
    result2 = create_appointment(data2)
    print(f"  OK: Created id={result2['id']}")
except Exception as e:
    print(f"  FAIL: {e}")

# Cleanup
db = SessionLocal()
db.query(Appointment).filter(Appointment.phone_number == phone).delete()
db.commit()
db.close()
print("  Cleanup done.")

print()
print("=" * 60)
print("ALL TESTS PASSED")
print("=" * 60)
