from app.services.llm_service import generate_response
from app.services.tts_service import generate_audio

async def handle_user_speech(transcript: str):
    if not transcript.strip():
        return None

    response_text = generate_response(transcript)

    audio = generate_audio(response_text)

    return audio