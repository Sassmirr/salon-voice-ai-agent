from app.config.database import SessionLocal
from app.models.appointment import Appointment
from app.utils.datetime_utils import now_ist, today_ist
from sqlalchemy import and_
from datetime import date, time, datetime
import asyncio
from app.utils.notification_manager import notification_manager


# ─────────────────────────────────────────────────────────
# CUSTOM EXCEPTIONS (catch by type, not by string)
# ─────────────────────────────────────────────────────────
class DuplicateBookingError(ValueError):
    """Raised when a customer already has a booking at the same date+time."""
    pass


class SlotFullError(ValueError):
    """Raised when the slot has reached its service capacity."""
    pass


# ─────────────────────────────────────────────────────────
# CREATE APPOINTMENT (with atomic duplicate guard)
# ─────────────────────────────────────────────────────────
async def create_appointment(data: dict):
    db = SessionLocal()
    try:
        phone = data.get("phone_number")
        appt_date = data.get("date")
        appt_time = data.get("time")
        service = data.get("service")
        source = data.get("source", "voice")

        # ── DUPLICATE CHECK: same person, same time slot ──
        existing = db.query(Appointment).filter(
            Appointment.phone_number == phone,
            Appointment.date == appt_date,
            Appointment.time == appt_time,
            Appointment.status == "booked"
        ).first()

        if existing:
            raise DuplicateBookingError(
                f"You already have a {existing.service} booked at that time. "
                f"Would you like a different time?"
            )

        # ── CAPACITY CHECK: slot-level per service ──
        if not is_slot_available(appt_date, appt_time, service):
            raise SlotFullError(
                "That slot is fully booked. Want to try a different time?"
            )

        appointment = Appointment(
            name=data.get("name"),
            phone_number=phone,
            service=service,
            date=appt_date,
            time=appt_time,
            status=data.get("status", "booked"),
            customer_id=data.get("customer_id")
        )
        db.add(appointment)
        db.commit()
        db.refresh(appointment)

        # TRIGGER NOTIFICATION
        notification_payload = {
            "customerName": appointment.name,
            "service": appointment.service,
            "time": appointment.time.strftime("%H:%M") if appointment.time else "",
            "status": appointment.status
        }
        await notification_manager.broadcast_event("appointment_created", notification_payload, source=source)

        return {
            "id": appointment.id,
            "name": appointment.name,
            "service": appointment.service,
            "date": appointment.date,
            "time": appointment.time,
        }

    finally:
        db.close()


# ─────────────────────────────────────────────────────────
# USER APPOINTMENTS (IST-aware, deduped)
# ─────────────────────────────────────────────────────────
def get_user_appointments(phone_number: str):
    """Get active (booked) appointments that haven't passed yet. Deduped by (service, date, time)."""
    db = SessionLocal()
    try:
        appointments = db.query(Appointment).filter(
            Appointment.phone_number == phone_number,
            Appointment.status == "booked"
        ).order_by(Appointment.date, Appointment.time).all()

        now = now_ist().replace(tzinfo=None)  # naive for comparison
        active = []
        seen = set()

        for a in appointments:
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


# ─────────────────────────────────────────────────────────
# SLOT AVAILABILITY
# ─────────────────────────────────────────────────────────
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

        service = get_service_by_name(service_name)

        if not service:
            return []

        capacity = service.capacity_per_slot
        now = now_ist().replace(tzinfo=None)
        today = today_ist()

        all_slots = generate_daily_slots()
        available = []

        for slot in all_slots:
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


# ─────────────────────────────────────────────────────────
# CANCELLATION
# ─────────────────────────────────────────────────────────
async def cancel_specific_appointment(phone_number: str, service=None, date=None, time=None, source="voice"):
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

        # TRIGGER NOTIFICATION
        notification_payload = {
            "customerName": appointment.name,
            "service": appointment.service,
            "time": appointment.time.strftime("%H:%M") if appointment.time else "",
            "status": "cancelled"
        }
        await notification_manager.broadcast_event("appointment_cancelled", notification_payload, source=source)

        return {
            "service": appointment.service,
            "date": appointment.date,
            "time": appointment.time
        }

    finally:
        db.close()


async def cancel_all_appointments(phone_number: str, source="voice"):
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
            
            # TRIGGER NOTIFICATION FOR EACH
            notification_payload = {
                "customerName": a.name,
                "service": a.service,
                "time": a.time.strftime("%H:%M") if a.time else "",
                "status": "cancelled"
            }
            await notification_manager.broadcast_event("appointment_cancelled", notification_payload, source=source)
            
            cancelled.append({
                "service": a.service,
                "date": a.date,
                "time": a.time
            })

        db.commit()
        return cancelled

    finally:
        db.close()

async def update_appointment(appt_id: str, data: dict, source="voice"):
    db = SessionLocal()
    try:
        appt = db.query(Appointment).filter(Appointment.id == appt_id).first()
        if not appt:
            raise Exception("Appointment not found")
        
        if "name" in data and data["name"] is not None: appt.name = data["name"]
        if "service" in data and data["service"] is not None: appt.service = data["service"]
        if "status" in data and data["status"] is not None: appt.status = data["status"]
        if "date" in data and data["date"]: 
            try:
                appt.date = datetime.strptime(data["date"], "%Y-%m-%d").date()
            except: pass
        if "time" in data and data["time"]: 
            try:
                appt.time = datetime.strptime(data["time"], "%H:%M").time()
            except: pass
            
        db.commit()
        db.refresh(appt)

        # TRIGGER NOTIFICATION
        notification_payload = {
            "customerName": appt.name,
            "service": appt.service,
            "time": appt.time.strftime("%H:%M") if appt.time else "",
            "status": appt.status
        }
        await notification_manager.broadcast_event("appointment_updated", notification_payload, source=source)

        return {"message": "Updated"}
    finally:
        db.close()


async def delete_appointment(appt_id: str, source="voice"):
    db = SessionLocal()
    try:
        appt = db.query(Appointment).filter(Appointment.id == appt_id).first()
        if appt:
            name = appt.name
            service = appt.service
            time_str = appt.time.strftime("%H:%M") if appt.time else ""
            
            db.delete(appt)
            db.commit()

            # TRIGGER NOTIFICATION
            notification_payload = {
                "customerName": name,
                "service": service,
                "time": time_str,
                "status": "deleted"
            }
            await notification_manager.broadcast_event("appointment_cancelled", notification_payload, source=source)
            
        return {"message": "Deleted"}
    finally:
        db.close()