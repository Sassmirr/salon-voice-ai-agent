import os
from fastapi import APIRouter, Request, HTTPException
from twilio.request_validator import RequestValidator
from dotenv import load_dotenv

from app.controllers.call_controller import incoming_call
from app.services.conversation_service import handle_conversation

load_dotenv()

router = APIRouter()

TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
PUBLIC_URL = os.getenv("PUBLIC_URL", "")


def validate_twilio_request(request: Request, form_data: dict) -> bool:
    """
    Validate that incoming requests are actually from Twilio
    using the X-Twilio-Signature header.
    """
    if not TWILIO_AUTH_TOKEN:
        # Can't validate without auth token — allow in dev
        return True

    validator = RequestValidator(TWILIO_AUTH_TOKEN)
    signature = request.headers.get("X-Twilio-Signature", "")

    # Reconstruct the full URL Twilio used
    url = str(request.url)
    # If behind ngrok/proxy, use PUBLIC_URL
    if PUBLIC_URL:
        url = PUBLIC_URL + request.url.path

    return validator.validate(url, form_data, signature)


@router.post("/incoming-call")
async def handle_call(request: Request):
    form_data = await request.form()
    form_dict = dict(form_data)

    if not validate_twilio_request(request, form_dict):
        print("⚠️ REJECTED: Invalid Twilio signature on /incoming-call")
        raise HTTPException(status_code=403, detail="Invalid request signature")

    return await incoming_call(request)


@router.post("/voice")
async def voice_webhook(request: Request):
    form_data = await request.form()
    form_dict = dict(form_data)

    if not validate_twilio_request(request, form_dict):
        print("⚠️ REJECTED: Invalid Twilio signature on /voice")
        raise HTTPException(status_code=403, detail="Invalid request signature")

    user_input = form_data.get("SpeechResult")
    phone_number = form_data.get("From")

    if not user_input:
        return {"message": "No speech detected"}

    response = await handle_conversation(user_input, phone_number)

    return {"response": response}