import os
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.config.database import engine, Base
from app.routes.call_routes import router as call_router
from app.routes.stream_routes import router as stream_router
from app.routes.sms_routes import router as sms_router
from app.models.service import Service
from app.models.appointment import Appointment
from app.models.customer import Customer

app = FastAPI(
    title="Salon Voice Agent",
    version="1.0"
)

# ✅ Static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# ✅ Create tables on startup (temporary until Alembic)
@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)

# ✅ Routes
app.include_router(call_router)
app.include_router(stream_router)
app.include_router(sms_router)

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