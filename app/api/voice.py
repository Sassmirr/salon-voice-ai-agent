from fastapi import APIRouter, Request
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse, Connect

router = APIRouter()

# 🔥 CHANGE THIS to your public URL
BASE_URL = "https://prefamiliar-comparably-florrie.ngrok-free.dev/incoming-call"


@router.post("/incoming-call")
async def incoming_call(request: Request):
    vr = VoiceResponse()

    # 🔥 Connect Twilio call to WebSocket
    connect = Connect()
    connect.stream(url=f"{BASE_URL}/ws/audio-stream")

    vr.append(connect)

    return Response(content=str(vr), media_type="application/xml")