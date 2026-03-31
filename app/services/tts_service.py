import httpx
import os
from dotenv import load_dotenv

load_dotenv()

ELEVEN_API_KEY = os.getenv("ELEVENLABS_API_KEY")
VOICE_ID = os.getenv("ELEVEN_VOICE_ID")


async def stream_speech(text: str):
    """Async TTS streaming via ElevenLabs. Yields audio chunks."""
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}/stream?output_format=ulaw_8000"

    headers = {
        "xi-api-key": ELEVEN_API_KEY,
        "Content-Type": "application/json"
    }

    payload = {
        "text": text,
        "model_id": "eleven_turbo_v2_5",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75
        }
    }

    async with httpx.AsyncClient() as client:
        async with client.stream("POST", url, json=payload, headers=headers, timeout=30.0) as response:
            if response.status_code != 200:
                body = await response.aread()
                raise Exception(f"TTS Error: {body.decode()}")

            async for chunk in response.aiter_bytes(chunk_size=320):
                if chunk:
                    yield chunk