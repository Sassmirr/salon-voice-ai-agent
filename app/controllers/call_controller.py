import os
from fastapi import Request
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse
from dotenv import load_dotenv

load_dotenv()

PUBLIC_URL = os.getenv("PUBLIC_URL", "")


async def incoming_call(request: Request):
    # Read call details from Twilio's POST data
    form_data = await request.form()

    # Determine the customer's phone number based on call direction
    direction = form_data.get("Direction", "inbound")
    if direction == "outbound-api":
        caller_phone = form_data.get("To", "unknown")
    else:
        caller_phone = form_data.get("From", "unknown")

    print(f"📞 Direction: {direction}, Customer Phone: {caller_phone}")

    response = VoiceResponse()

    response.say("Hello! Thanks for calling Samir's Salon. Please continue the conversation in English.")

    connect = response.connect()

    # Use PUBLIC_URL from .env instead of hardcoded ngrok URL
    ws_url = PUBLIC_URL.replace("https://", "wss://").replace("http://", "ws://")
    stream = connect.stream(url=f"{ws_url}/ws/audio-stream")

    # Pass the real phone number as a custom parameter to the WebSocket stream
    stream.parameter(name="callerPhone", value=caller_phone)

    # Keep the call alive
    response.pause(length=60)

    return Response(
        content=str(response),
        media_type="application/xml"
    )