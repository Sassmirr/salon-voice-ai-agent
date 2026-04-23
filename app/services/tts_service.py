import httpx
import os
import audioop
import hashlib
import time
import asyncio
from dotenv import load_dotenv

load_dotenv()

# API Keys & IDs
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")
ELEVEN_API_KEY = os.getenv("ELEVENLABS_API_KEY")
ELEVEN_VOICE_ID = os.getenv("ELEVEN_VOICE_ID")
ELEVEN_MODEL_ID = os.getenv("ELEVEN_MODEL_ID", "eleven_flash_v2_5")

# Cache Settings
CACHE_DIR = "app/static/audio/cache"
os.makedirs(CACHE_DIR, exist_ok=True)

# Ensure robust, connection-pooled client exists
_http_client = httpx.AsyncClient()

async def _stream_deepgram(text: str):
    """Fallback: Async TTS streaming via Deepgram Aura. Yields raw mu-law audio chunks."""
    url = "https://api.deepgram.com/v1/speak?model=aura-stella-en&encoding=mulaw&sample_rate=8000&container=none"
    headers = {
        "Authorization": f"Token {DEEPGRAM_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {"text": text}

    try:
        async with _http_client.stream("POST", url, json=payload, headers=headers, timeout=30.0) as response:
            if response.status_code != 200:
                body = await response.aread()
                raise Exception(f"Deepgram TTS Error: {body.decode()}")

            async for chunk in response.aiter_bytes(chunk_size=320):
                if chunk:
                    yield chunk
    except Exception as e:
        print(f"❌ Fallback Deepgram TTS Error: {e}")

async def stream_speech(text: str):
    """
    Primary TTS streaming via ElevenLabs with PCM->ulaw conversion, 
    caching, and fallback.
    """
    if not text.strip():
        return

    start_time = time.monotonic()
    
    # 1. Check Cache
    cache_key = hashlib.sha256(f"{text}_{ELEVEN_VOICE_ID}".encode()).hexdigest()
    cache_path = os.path.join(CACHE_DIR, f"{cache_key}.ulaw")

    if os.path.exists(cache_path):
        print(f"📦 TTS [Cache Hit] for: '{text[:30]}...'")
        with open(cache_path, "rb") as f:
            while chunk := f.read(320):
                yield chunk
        return

    # 2. Try ElevenLabs
    print(f"🔊 TTS [ElevenLabs Request] for: '{text[:30]}...'")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE_ID}/stream"
    headers = {
        "xi-api-key": ELEVEN_API_KEY,
        "Content-Type": "application/json",
        "accept": "audio/mpeg" # Note: we use query param for PCM
    }
    # For lowest latency, use pcm_8000 and the ultra-low latency model
    params = {"output_format": "pcm_8000"}
    payload = {
        "text": text,
        "model_id": ELEVEN_MODEL_ID,
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.8
        }
    }

    try:
        first_chunk = True
        
        async with _http_client.stream("POST", url, json=payload, headers=headers, params=params, timeout=30.0) as response:
            if response.status_code != 200:
                body = await response.aread()
                raise Exception(f"ElevenLabs Error ({response.status_code}): {body.decode()}")

            # Use a context manager to ensure the file is closed 
            with open(cache_path, "wb") as cache_file:
                # 16-bit PCM is 2 bytes per sample. μ-law is 1 byte per sample.
                # ElevenLabs yields PCM chunks. We convert them to μ-law.
                async for pcm_chunk in response.aiter_bytes(chunk_size=640): # 640 bytes PCM = 320 samples = 320 bytes μ-law
                    if pcm_chunk:
                        # Convert PCM (16-bit, 8000Hz) to μ-law (8-bit, 8000Hz)
                        ulaw_chunk = audioop.lin2ulaw(pcm_chunk, 2)
                        
                        if first_chunk:
                            # Logging & 50ms Silence Padding
                            latency = (time.monotonic() - start_time) * 1000
                            print(f"⏱️ TTS [First Chunk] in {latency:.0f}ms")
                            
                            # 50ms silence = 400 bytes in μ-law 8000Hz
                            silence = b'\xff' * 400 
                            ulaw_chunk = silence + ulaw_chunk
                            first_chunk = False
                        
                        cache_file.write(ulaw_chunk)
                        yield ulaw_chunk
        
        total_time = (time.monotonic() - start_time) * 1000
        print(f"✅ TTS [Complete] in {total_time:.0f}ms")

    except Exception as e:
        print(f"⚠️ ElevenLabs Failed: {e}. Falling back to Deepgram...")
        
        # Ensure file is closed before removal (the 'with' block above handles successful cases, 
        # but if we failed before entering the with block or during it, we might need to check file existence)
        if os.path.exists(cache_path):
            try:
                os.remove(cache_path) # Cleanup failed/empty cache
            except Exception as ex:
                print(f"⚠️ Could not remove failed cache file: {ex}")
        
        async for chunk in _stream_deepgram(text):
            yield chunk
