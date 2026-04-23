import os
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config.database import engine, Base
from app.routes.call_routes import router as call_router
from app.routes.stream_routes import router as stream_router
from app.routes.sms_routes import router as sms_router
from app.models.service import Service
from app.models.appointment import Appointment
from app.models.customer import Customer
from app.models.call_log import CallLog
from app.models.notification import Notification
from app.models.manager import Manager

app = FastAPI(
    title="Salon Voice Agent",
    version="1.0"
)

origins = [
    "https://salon-voice-ai-agent.vercel.app",
    "http://localhost:5173",
    "http://localhost:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ✅ Static files
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# ✅ Create tables on startup (temporary until Alembic)
@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    from sqlalchemy import text
    # Migration: add customer_id column
    try:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE appointments ADD COLUMN customer_id VARCHAR"))
    except Exception:
        pass
    # Migration: unique index on (phone_number, date, time) for booked appointments
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_phone_date_time_booked "
                "ON appointments (phone_number, date, time) "
                "WHERE status = 'booked'"
            ))
            print("[OK] Unique booking index ensured")
    except Exception as e:
        print(f"[WARN] Unique index migration skipped: {e}")

# ✅ Routes
app.include_router(call_router)
app.include_router(stream_router)
app.include_router(sms_router)
from app.routes.dashboard_routes import router as dashboard_router
app.include_router(dashboard_router)

# ✅ Health check
@app.get("/")
def health():
    return {"status": "Voice AI agent running"}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)

@app.get("/ping")
def ping():
    return {"status": "alive"}