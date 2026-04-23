from typing import List, Dict, Any
from fastapi import WebSocket
import json
import uuid
from datetime import datetime
import logging
from app.config.database import SessionLocal
from app.models.notification import Notification

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"[WS] Dashboard connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"[WS] Dashboard disconnected. Total: {len(self.active_connections)}")

    def _generate_message(self, event_type: str, data: Dict[str, Any]) -> str:
        name = data.get("customerName", "A customer")
        service = data.get("service", "a service")
        time = data.get("time", "")
        
        if event_type == "appointment_created":
            return f"New booking: {service} for {name} at {time}"
        elif event_type == "appointment_cancelled":
            return f"Booking cancelled: {service} for {name} at {time}"
        elif event_type == "appointment_updated":
            return f"Booking updated: {service} for {name} moved to {time}"
        return "New update received"

    async def broadcast_event(self, event_type: str, payload: Dict[str, Any], source: str = "voice"):
        """
        Production-grade notification broadcast:
        1. Create structured event
        2. Save to database for offline persistence
        3. Broadcast to all active WebSocket connections
        """
        event_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().isoformat()
        
        # Generate human-readable message
        message = self._generate_message(event_type, payload)
        
        event_obj = {
            "id": event_id,
            "type": event_type,
            "message": message,
            "customerName": payload.get("customerName"),
            "service": payload.get("service"),
            "time": payload.get("time"),
            "status": payload.get("status"),
            "source": source,
            "timestamp": timestamp
        }

        # 1. PERSIST TO DATABASE
        db = SessionLocal()
        try:
            db_notification = Notification(
                id=event_id,
                type=event_type,
                message=message,
                data=payload,
                source=source,
                timestamp=datetime.fromisoformat(timestamp)
            )
            db.add(db_notification)
            db.commit()
            logger.info(f"[DB] Notification {event_id} persisted to DB.")

            # ── SEND EMAIL NOTIFICATION (Resend) ──
            from app.models.manager import Manager
            manager = db.query(Manager).first() # Get the salon manager
            if manager and manager.email:
                from app.services.email_service import send_appointment_email, generate_appointment_html
                subject = f"{event_type.replace('_', ' ').title()}: {payload.get('service')} - {payload.get('customerName')}"
                html_content = generate_appointment_html(event_type, {**payload, "source": source})
                send_appointment_email(manager.email, subject, html_content)
                logger.info(f"[EMAIL] Email notification triggered for {manager.email}")

        except Exception as e:
            logger.error(f"[FAIL] Failed to persist or email notification: {e}")
            db.rollback()
        finally:
            db.close()

        # 2. BROADCAST VIA WEBSOCKET
        logger.info(f"[WS] Broadcasting {event_type} to {len(self.active_connections)} clients...")
        
        json_payload = json.dumps(event_obj)
        
        # Send to all active connections
        for connection in self.active_connections[:]:
            try:
                await connection.send_text(json_payload)
            except Exception as e:
                logger.error(f"[WARN] Failed to send to connection: {e}")

    async def broadcast_update(self):
        """Legacy support for simple update triggers."""
        logger.info(f"[WS] Broadcasting legacy update to {len(self.active_connections)} clients...")
        for connection in self.active_connections:
            try:
                await connection.send_text("UPDATE_ANALYTICS")
            except Exception as e:
                logger.error(f"[WARN] Legacy broadcast failed: {e}")


# Create a global instance
notification_manager = ConnectionManager()
