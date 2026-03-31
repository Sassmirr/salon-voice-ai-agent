from app.config.database import SessionLocal
from app.models.appointment import Appointment
from sqlalchemy import and_
from datetime import date, time, datetime


def create_appointment(data: dict): 
    db = SessionLocal()
    try:
        # 🔥 SAFETY CHECK
        if not is_slot_available(data["date"], data["time"], data["service"]):
            raise Exception("That slot is fully booked. Want to try a different time?")

        appointment = Appointment(**data)
        db.add(appointment)
        db.commit()
        db.refresh(appointment)

        return {
            "id": appointment.id,
            "name": appointment.name,
            "service": appointment.service,
            "date": appointment.date,
            "time": appointment.time,
        }

    finally:
        db.close()


def get_user_appointments(phone_number: str):
    """Get active (booked) appointments that haven't passed yet. Deduped by (service, date, time)."""
    db = SessionLocal()
    try:
        appointments = db.query(Appointment).filter(
            Appointment.phone_number == phone_number,
            Appointment.status == "booked"
        ).order_by(Appointment.date, Appointment.time).all()

        now = datetime.now()
        active = []
        seen = set()  # Dedup key: (service, date, time)

        for a in appointments:
            # Filter out past appointments — auto-mark them as completed
            appt_datetime = datetime.combine(a.date, a.time)
            if appt_datetime < now:
                a.status = "completed"
                db.commit()
                continue

            dedup_key = (a.service, a.date, a.time)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            active.append({
                "id": a.id,
                "name": a.name,
                "service": a.service,
                "date": a.date,
                "time": a.time,
            })

        return active

    finally:
        db.close()


from app.services.service_service import get_service_by_name


def is_slot_available(check_date, check_time, service_name):
    db = SessionLocal()
    try:
        service = get_service_by_name(service_name)

        if not service:
            return False

        capacity = service.capacity_per_slot

        count = db.query(Appointment).filter(
            Appointment.date == check_date,
            Appointment.time == check_time,
            Appointment.service == service_name,
            Appointment.status == "booked"
        ).count()

        return count < capacity

    finally:
        db.close()

def get_available_slots(check_date, service_name):
    db = SessionLocal()
    try:
        from app.utils.slot_utils import generate_daily_slots
        from app.services.service_service import get_service_by_name

        service = get_service_by_name(service_name)

        if not service:
            return []

        capacity = service.capacity_per_slot
        now = datetime.now()
        today = date.today()

        all_slots = generate_daily_slots()
        available = []

        for slot in all_slots:
            # Skip past slots if checking today
            if check_date == today:
                slot_dt = datetime.combine(today, slot)
                if slot_dt <= now:
                    continue

            count = db.query(Appointment).filter(
                Appointment.date == check_date,
                Appointment.time == slot,
                Appointment.service == service_name,
                Appointment.status == "booked"
            ).count()

            if count < capacity:
                available.append(slot)

        return available

    finally:
        db.close()

def cancel_specific_appointment(phone_number: str, service=None, date=None, time=None):
    db = SessionLocal()
    try:
        query = db.query(Appointment).filter(
            Appointment.phone_number == phone_number,
            Appointment.status == "booked"
        )

        if service:
            query = query.filter(Appointment.service == service)

        if date:
            query = query.filter(Appointment.date == date)

        if time:
            query = query.filter(Appointment.time == time)

        appointments = query.all()

        if not appointments:
            raise Exception("No matching appointment found.")

        if len(appointments) > 1:
            raise Exception("Multiple bookings found. Please specify which one.")

        appointment = appointments[0]

        appointment.status = "cancelled"
        db.commit()

        return {
            "service": appointment.service,
            "date": appointment.date,
            "time": appointment.time
        }

    finally:
        db.close()


def cancel_all_appointments(phone_number: str):
    """Cancel ALL active appointments for a customer. Returns list of cancelled appointments."""
    db = SessionLocal()
    try:
        appointments = db.query(Appointment).filter(
            Appointment.phone_number == phone_number,
            Appointment.status == "booked"
        ).all()

        if not appointments:
            return []

        cancelled = []
        for a in appointments:
            a.status = "cancelled"
            cancelled.append({
                "service": a.service,
                "date": a.date,
                "time": a.time
            })

        db.commit()
        return cancelled

    finally:
        db.close()