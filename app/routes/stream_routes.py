from fastapi import APIRouter, WebSocket
from app.controllers.stream_controller import audio_stream

router = APIRouter()

@router.websocket("/ws/audio-stream")
async def websocket_endpoint(websocket: WebSocket):
    await audio_stream(websocket)