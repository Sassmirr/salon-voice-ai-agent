import httpx
import os
from dotenv import load_dotenv

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")


# Ensure robust, connection-pooled client exists
_http_client = httpx.AsyncClient()

async def stream_speech(text: str):
    """Async TTS streaming via Deepgram Aura. Yields raw mu-law audio chunks."""
    # Aura TTS url for Twilio: raw mu-law encoding at 8000 Hz, with NO container (no WAV header)
    # Using 'aura-stella-en' as it is generally the clearest and highest quality for phone calls.
    url = "https://api.deepgram.com/v1/speak?model=aura-stella-en&encoding=mulaw&sample_rate=8000&container=none"

    headers = {
        "Authorization": f"Token {DEEPGRAM_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "text": text
    }

    try:
        async with _http_client.stream("POST", url, json=payload, headers=headers, timeout=30.0) as response:
            if response.status_code != 200:
                body = await response.aread()
                raise Exception(f"Deepgram TTS Error: {body.decode()}")

            async for chunk in response.aiter_bytes(chunk_size=320):
                if chunk:
                    yield chunk
    except Exception as e:
        print("❌ Deepgram TTS Error:", e)
        return
