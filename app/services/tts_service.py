import os
import io
import asyncio
from deepgram import DeepgramClient
from pydub import AudioSegment

deepgram = DeepgramClient(os.getenv("DEEPGRAM_API_KEY"))


async def stream_speech(text: str):
    """Deepgram TTS → convert → stream in chunks (Twilio compatible)"""
    try:
        # 🔹 Step 1: Generate TTS
        response = await deepgram.speak.v1.audio.generate(
            text=text,
            model="aura-asteria-en",
        )

        audio_bytes = response.stream.read()

        # 🔹 Step 2: Convert to mulaw 8kHz (Twilio requirement)
        audio = AudioSegment.from_file(io.BytesIO(audio_bytes), format="wav")
        audio = audio.set_frame_rate(8000).set_channels(1)

        buffer = io.BytesIO()
        audio.export(buffer, format="wav", codec="pcm_mulaw")

        mulaw_audio = buffer.getvalue()

        # 🔹 Step 3: Stream in chunks (like ElevenLabs)
        chunk_size = 320  # Twilio-friendly

        for i in range(0, len(mulaw_audio), chunk_size):
            chunk = mulaw_audio[i:i + chunk_size]
            if chunk:
                yield chunk
                await asyncio.sleep(0.02)  # simulate real-time streaming

    except Exception as e:
        print("❌ Deepgram TTS Error:", e)
        return
