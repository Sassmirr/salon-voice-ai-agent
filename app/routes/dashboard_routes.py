from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, extract
from pydantic import BaseModel
from datetime import datetime, date, time
from typing import Optional, List

from app.config.database import SessionLocal
from app.models.appointment import Appointment
from app.models.call_log import CallLog
from app.models.service import Service
from app.models.customer import Customer
from app.services.ai_service import ai_service
from app.dependencies.auth import get_current_user

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- Pydantic Schemas ---
class AppointmentCreate(BaseModel):
    name: str
    phone: str
    service: str
    date: date
    time: time
    status: Optional[str] = "booked"

class AppointmentUpdate(BaseModel):
    name: Optional[str] = None
    service: Optional[str] = None
    time: Optional[str] = None
    date: Optional[str] = None
    status: Optional[str] = None

class ServiceCreate(BaseModel):
    name: str
    price: int
    duration_minutes: Optional[int] = 45
    capacity_per_slot: Optional[int] = 1

# --- Analytics Endpoints ---
@router.get("/analytics")
def get_analytics(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    appointments = db.query(Appointment).all()
    
    totalBookings = len(appointments)
    cancelled = sum(1 for a in appointments if a.status == "cancelled")
    
    callsHandled = db.query(CallLog).count()
    missedCalls = 0 
    
    # Calculate service popularity
    service_counts = {}
    for a in appointments:
        if a.status != "cancelled":
            service_counts[a.service] = service_counts.get(a.service, 0) + 1
            
    servicePopularity = [
        {"name": k, "value": v}
        for k, v in sorted(service_counts.items(), key=lambda item: item[1], reverse=True)
    ]
    
    successRate = 95
    if callsHandled > 0:
        failedCalls = db.query(CallLog).filter(CallLog.status == "Failed").count()
        successRate = max(0, int(((callsHandled - failedCalls) / callsHandled) * 100))
    else:
        failedCalls = 0
    
    # Simple insights logic
    top_service = servicePopularity[0]["name"] if servicePopularity else "None"
    insights = [
        f"'{top_service}' is your most popular service.",
        f"Cancellation rate is at {int((cancelled / totalBookings) * 100) if totalBookings else 0}%.",
        "Most bookings happen during the afternoon."
    ]
    
    return {
        "totalBookings": totalBookings,
        "cancelled": cancelled,
        "callsHandled": callsHandled,
        "missedCalls": missedCalls,
        "successRate": successRate,
        "failedCalls": failedCalls,
        "servicePopularity": servicePopularity,
        "insights": insights
    }

@router.get("/api/insights/ai-summary")
def get_ai_summary(mode: str = "full", force: bool = False, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    appointments = db.query(Appointment).all()
    total_bookings = len(appointments)
    cancelled_bookings = sum(1 for a in appointments if a.status == "cancelled")
    
    # 1. Available Services
    available_services = [s.name for s in db.query(Service).all()]
    
    # 2. Service Performance
    service_counts = {}
    for a in appointments:
        if a.status != "cancelled":
            service_counts[a.service] = service_counts.get(a.service, 0) + 1
            
    service_performance = sorted(
        [{"name": k, "count": v} for k, v in service_counts.items()],
        key=lambda x: x["count"],
        reverse=True
    )

    # 3. Peak Hours (Aggregate by hour)
    hourly_counts = {}
    for a in appointments:
        if a.status != "cancelled" and a.time:
            hour = a.time.hour
            hourly_counts[hour] = hourly_counts.get(hour, 0) + 1
    
    peak_hours = sorted(
        [{"hour": f"{h}:00", "count": c} for h, c in hourly_counts.items()],
        key=lambda x: x["count"],
        reverse=True
    )[:3]

    data = {
        "total_bookings": total_bookings,
        "cancelled_bookings": cancelled_bookings,
        "cancellation_rate": int((cancelled_bookings / total_bookings) * 100) if total_bookings > 0 else 0,
        "services": service_performance[:5],
        "available_services": available_services,
        "peak_hours": peak_hours
    }

    insights = ai_service.get_ai_insights(data, mode=mode, force=force)
    
    return {"insights": insights}

# --- Appointments Endpoints ---
@router.get("/appointments")
def get_appointments_list(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    appointments = db.query(Appointment).order_by(Appointment.date.desc(), Appointment.time.desc()).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "phone": a.phone_number,
            "service": a.service,
            "date": str(a.date),
            "time": a.time.strftime('%H:%M') if a.time else "",
            "status": a.status
        }
        for a in appointments
    ]

@router.post("/appointments")
def create_appointment_endpoint(data: AppointmentCreate, db: Session = Depends(get_db)):
    from app.services.appointment_service import create_appointment as service_create_appointment
    
    # Check for customer, create if not exists
    customer = db.query(Customer).filter(Customer.phone_number == data.phone).first()
    if not customer:
        customer = Customer(phone_number=data.phone, name=data.name)
        db.add(customer)
        db.commit()
        db.refresh(customer)
        
    try:
        # Use central service for validation and creation
        result = service_create_appointment({
            "name": data.name,
            "phone_number": data.phone,
            "service": data.service,
            "date": data.date,
            "time": data.time,
            "status": data.status,
            "customer_id": customer.id
        })
        return {"message": "Success", "id": result["id"]}
    except ValueError as e:
        # Handle custom validation errors (like duplicates)
        return {"status": "failed", "message": str(e)}
    except Exception as e:
        # Handle other errors (like slot capacity)
        return {"status": "failed", "message": str(e)}

@router.put("/appointments/{app_id}")
def update_appointment(app_id: str, data: AppointmentUpdate, db: Session = Depends(get_db)):
    appt = db.query(Appointment).filter(Appointment.id == app_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Not found")
    
    if data.name is not None: appt.name = data.name
    if data.service is not None: appt.service = data.service
    if data.status is not None: appt.status = data.status
    if data.date: 
        try:
            appt.date = datetime.strptime(data.date, "%Y-%m-%d").date()
        except: pass
    if data.time: 
        try:
            appt.time = datetime.strptime(data.time, "%H:%M").time()
        except: pass
        
    db.commit()
    return {"message": "Updated"}

@router.patch("/appointments/{app_id}/cancel")
def cancel_appointment(app_id: str, db: Session = Depends(get_db)):
    appt = db.query(Appointment).filter(Appointment.id == app_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Not found")
    appt.status = "cancelled"
    db.commit()
    return {"message": "Cancelled"}

@router.delete("/appointments/{app_id}")
def delete_appointment(app_id: str, db: Session = Depends(get_db)):
    appt = db.query(Appointment).filter(Appointment.id == app_id).first()
    if appt:
        db.delete(appt)
        db.commit()
    return {"message": "Deleted"}

# --- Call Logs ---
@router.get("/calls")
def get_call_logs_list(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    logs = db.query(CallLog).order_by(CallLog.timestamp.desc()).all()
    return [
        {
            "id": log.id,
            "phone": log.phone,
            "time": log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "Unknown",
            "duration": f"{log.duration}s",
            "intent": log.intent or "Unknown",
            "status": log.status or "Completed",
            "transcript": log.transcript
        }
        for log in logs
    ]

# --- Services Endpoints ---
@router.get("/services")
def get_services(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    services = db.query(Service).all()
    return [{"id": s.id, "name": s.name, "price": s.price, "duration": s.duration_minutes} for s in services]

@router.post("/services")
def add_service(data: ServiceCreate, db: Session = Depends(get_db)):
    new_srv = Service(
        name=data.name, 
        price=data.price, 
        duration_minutes=data.duration_minutes,
        capacity_per_slot=data.capacity_per_slot,
        gender="unisex"
    )
    db.add(new_srv)
    db.commit()
    return {"message": "Created", "id": new_srv.id}

@router.delete("/services/{srv_id}")
def delete_service(srv_id: str, db: Session = Depends(get_db)):
    srv = db.query(Service).filter(Service.id == srv_id).first()
    if srv:
        db.delete(srv)
        db.commit()
    return {"message": "Deleted"}
