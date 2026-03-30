import requests
import os
from dotenv import load_dotenv

load_dotenv()

ELEVEN_API_KEY = os.getenv("ELEVENLABS_API_KEY")
VOICE_ID = os.getenv("ELEVEN_VOICE_ID")


def stream_speech(text: str):
    # output_format must be a query parameter, NOT in the JSON body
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

    response = requests.post(url, json=payload, headers=headers, stream=True)

    if response.status_code != 200:
        raise Exception(f"TTS Error: {response.text}")

    for chunk in response.iter_content(chunk_size=320):  # 🔥 small chunks
        if chunk:
            yield chunk