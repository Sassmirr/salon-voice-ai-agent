import asyncio
import os
import io
import time
import pygame
from deepgram import DeepgramClient

from app.services.conversation_service import handle_conversation

print("\n📞 Salon Voice Agent Simulation Started\n")

# 🔑 Deepgram setup
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

if not DEEPGRAM_API_KEY:
    raise ValueError("❌ Please set DEEPGRAM_API_KEY in your environment variables")

deepgram = DeepgramClient(api_key=DEEPGRAM_API_KEY)

# 🎧 Initialize pygame audio once
pygame.mixer.init()

# active "caller"
current_user = None


# 🔊 Deepgram TTS (in-memory, no file)
def speak_text(text):
    try:
        response = deepgram.speak.v1.audio.generate(
            text=text,
            model="aura-asteria-en",
            encoding="mp3"
        )

        audio_bytes = response

        audio_stream = io.BytesIO(audio_bytes)

        pygame.mixer.music.load(audio_stream, "mp3")
        pygame.mixer.music.play()

        while pygame.mixer.music.get_busy():
            time.sleep(0.05)

    except Exception as e:
        print("❌ Deepgram TTS Error:", e)


async def chat():
    global current_user

    while True:
        print("\n-----------------------------")

        if not current_user:
            user = input("📱 Enter phone number (or 'exit'): ")

            if user.lower() in ["exit", "quit"]:
                break

            current_user = user.strip()
            print(f"\n✅ Connected as: {current_user}")
            continue

        print(f"\n👤 ({current_user})")

        msg = input("You: ")

        if msg.lower() in ["exit", "quit"]:
            break

        if msg.lower() == "switch":
            current_user = None
            print("\n🔄 Switching user...")
            continue

        try:
            # 🧠 Your existing logic (UNCHANGED)
            response = await handle_conversation(msg, current_user)

            print(f"🤖 AI: {response}")

            # 🔊 Speak response
            speak_text(response)

        except Exception as e:
            print(f"❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(chat())