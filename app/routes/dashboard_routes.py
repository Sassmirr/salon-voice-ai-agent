from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, extract
from pydantic import BaseModel
from datetime import datetime, date, time, timedelta
from typing import Optional, List, Union

from app.config.database import SessionLocal
from app.models.appointment import Appointment
from app.models.call_log import CallLog
from app.models.service import Service
from app.models.customer import Customer
from app.services.ai_service import ai_service
from app.dependencies.auth import get_current_user
from app.models.manager import Manager
from app.utils.notification_manager import notification_manager
from fastapi import WebSocket, WebSocketDisconnect

router = APIRouter()

# --- Pydantic Schemas ---
class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    age: Optional[Union[int, str]] = None
    address: Optional[str] = None
    salon_address: Optional[str] = None
    salon_name: Optional[str] = None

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

# --- Profile Endpoints ---
@router.get("/profile")
def get_profile(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    uid = user.get("uid")
    manager = db.query(Manager).filter(Manager.id == uid).first()
    if not manager:
        manager = Manager(id=uid, email=user.get("email"))
        db.add(manager)
        db.commit()
        db.refresh(manager)
    return manager

@router.put("/profile")
def update_profile(data: ProfileUpdate, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    uid = user.get("uid")
    manager = db.query(Manager).filter(Manager.id == uid).first()
    if not manager:
        manager = Manager(id=uid)
        db.add(manager)
    
    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        if key == "age":
            if value == "" or value is None:
                setattr(manager, key, None)
            else:
                try:
                    setattr(manager, key, int(value))
                except (ValueError, TypeError):
                    setattr(manager, key, None)
        else:
            setattr(manager, key, value)
    
    db.commit()
    db.refresh(manager)
    return manager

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
    today = datetime.now().date()
    start_date = today - timedelta(days=29)

    trend_results = db.query(
        Appointment.date,
        func.count(Appointment.id)
    ).filter(
        Appointment.date >= start_date,
        Appointment.status != "cancelled"
    ).group_by(
        Appointment.date
    ).all()

    trend_map = {str(r[0]): r[1] for r in trend_results}

    booking_trends = []
    for i in range(30):
        day = start_date + timedelta(days=i)
        day_str = str(day)
        booking_trends.append({
            "name": day.strftime("%a %d %b"),
            "bookings": trend_map.get(day_str, 0)
        })
        
    return {
        "totalBookings": totalBookings,
        "cancelled": cancelled,
        "callsHandled": callsHandled,
        "missedCalls": missedCalls,
        "successRate": successRate,
        "failedCalls": failedCalls,
        "servicePopularity": servicePopularity,
        "insights": insights,
        "bookingTrends": booking_trends
    }

@router.get("/analytics/booking-trends")
def get_booking_trends(days: int = 30, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    # Explicitly ensure the fields are 'name' and 'bookings'
    print(f"DEBUG: Backend received days={days}")
    today = datetime.now().date()
    start_date = today - timedelta(days=days-1)
    
    results = db.query(
        Appointment.date,
        func.count(Appointment.id)
    ).filter(
        Appointment.date >= start_date,
        Appointment.status != "cancelled"
    ).group_by(
        Appointment.date
    ).all()

    data_map = {str(r[0]): r[1] for r in results}

    final_data = []
    for i in range(days):
        d = start_date + timedelta(days=i)
        day_str = str(d)
        final_data.append({
            "name": d.strftime("%a %d %b"),
            "bookings": data_map.get(day_str, 0)
        })
    return final_data

@router.websocket("/ws/dashboard-updates")
async def dashboard_updates_websocket(websocket: WebSocket):
    await notification_manager.connect(websocket)
    try:
        while True:
            # Keep connection alive, wait for client to close
            await websocket.receive_text()
    except WebSocketDisconnect:
        notification_manager.disconnect(websocket)
    except Exception as e:
        print(f"WebSocket error: {e}")
        notification_manager.disconnect(websocket)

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
from app.models.notification import Notification

# --- Notifications Endpoints ---
@router.get("/notifications")
def get_notifications(limit: int = 20, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    notifications = db.query(Notification).order_by(Notification.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": n.id,
            "type": n.type,
            "message": n.message,
            "data": n.data,
            "read": n.read,
            "source": n.source,
            "timestamp": n.timestamp.isoformat()
        }
        for n in notifications
    ]

@router.patch("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    notif = db.query(Notification).filter(Notification.id == notif_id).first()
    if notif:
        notif.read = True
        db.commit()
    return {"message": "Success"}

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
async def create_appointment_endpoint(data: AppointmentCreate, db: Session = Depends(get_db)):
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
        result = await service_create_appointment({
            "name": data.name,
            "phone_number": data.phone,
            "service": data.service,
            "date": data.date,
            "time": data.time,
            "status": data.status,
            "customer_id": customer.id,
            "source": "dashboard"
        })
        return {"message": "Success", "id": result["id"]}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/appointments/{app_id}")
async def update_appointment_endpoint(app_id: str, data: AppointmentUpdate):
    from app.services.appointment_service import update_appointment as service_update_appointment
    try:
        result = await service_update_appointment(app_id, data.dict(exclude_unset=True), source="dashboard")
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.patch("/appointments/{app_id}/cancel")
async def cancel_appointment_endpoint(app_id: str, db: Session = Depends(get_db)):
    from app.services.appointment_service import cancel_specific_appointment
    appt = db.query(Appointment).filter(Appointment.id == app_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Not found")
    
    try:
        await cancel_specific_appointment(appt.phone_number, service=appt.service, date=appt.date, time=appt.time, source="dashboard")
        return {"message": "Cancelled"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.delete("/appointments/{app_id}")
async def delete_appointment_endpoint(app_id: str):
    from app.services.appointment_service import delete_appointment as service_delete_appointment
    try:
        result = await service_delete_appointment(app_id, source="dashboard")
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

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
