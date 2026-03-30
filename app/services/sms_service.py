import os
import asyncio
from dotenv import load_dotenv
from twilio.rest import Client

load_dotenv()

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER", "")
PUBLIC_URL = os.getenv("PUBLIC_URL", "")

# Initialize Twilio client
client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

SALON_NAME = "Samir's Salon"


def _send_sms(to: str, body: str):
    """Send an SMS via Twilio (blocking call)."""
    try:
        if not TWILIO_PHONE_NUMBER:
            print("⚠️ TWILIO_PHONE_NUMBER not set, skipping SMS")
            return

        message = client.messages.create(
            body=body,
            from_=TWILIO_PHONE_NUMBER,
            to=to
        )
        print(f"📱 SMS sent to {to}: {message.sid}")

    except Exception as e:
        print(f"❌ SMS Error: {e}")


async def send_sms_async(to: str, body: str):
    """Non-blocking SMS send — fires in background."""
    await asyncio.to_thread(_send_sms, to, body)


def _format_date(d):
    """Format date for SMS display."""
    if not d:
        return "unknown date"
    return d.strftime("%B %d, %Y")


def _format_time(t):
    """Format time for SMS display."""
    if not t:
        return "unknown time"
    from datetime import datetime
    dt = datetime.combine(datetime.today(), t)
    hour = int(dt.strftime("%I"))
    ampm = dt.strftime("%p")
    if t.minute == 0:
        return f"{hour}:{t.strftime('%M')} {ampm}"
    return f"{hour}:{t.strftime('%M')} {ampm}"


async def send_booking_sms(phone_number: str, appointment: dict):
    """Send booking confirmation SMS."""
    name = appointment.get("name", "Customer")
    service = appointment.get("service", "appointment")
    date_str = _format_date(appointment.get("date"))
    time_str = _format_time(appointment.get("time"))

    body = (
        f"Samir's Salon: Hi {name}, your {service} is confirmed for "
        f"{date_str} at {time_str}. See you!"
    )

    await send_sms_async(phone_number, body)


async def send_cancellation_sms(phone_number: str, appointment: dict):
    """Send cancellation confirmation SMS."""
    service = appointment.get("service", "appointment")
    date_str = _format_date(appointment.get("date"))
    time_str = _format_time(appointment.get("time"))

    body = (
        f"Samir's Salon: Your {service} on "
        f"{date_str} at {time_str} has been cancelled."
    )

    await send_sms_async(phone_number, body)


async def send_modification_sms(phone_number: str, old_appointment: dict, new_details: str):
    """Send modification confirmation SMS."""
    old_service = old_appointment.get("service", "appointment")

    body = (
        f"Samir's Salon: Your {old_service} booking has been modified. "
        f"Call us for details."
    )

    await send_sms_async(phone_number, body)

