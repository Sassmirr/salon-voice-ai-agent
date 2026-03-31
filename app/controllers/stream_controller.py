import json
import base64
import os
import asyncio
import websockets

from dotenv import load_dotenv
from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.services.tts_service import stream_speech
from app.services.conversation_service import handle_conversation

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

DEEPGRAM_URL = (
    "wss://api.deepgram.com/v1/listen"
    "?encoding=mulaw"
    "&sample_rate=8000"
    "&model=nova-2"
    "&utterance_end_ms=1500"
    "&interim_results=true"
    "&endpointing=400"
    "&vad_events=true"
)

# ── Latency: Deepgram endpointing=400ms detects end-of-speech,
#    then we add a 250ms debounce to catch rapid follow-ups.
#    Total: ~650ms from user stop → processing starts.
#    UtteranceEnd (1.5s) is kept as safety net only.
SPEECH_FINAL_DEBOUNCE = 0.25  # 250ms — short enough for responsive turns


async def audio_stream(websocket: WebSocket):
    await websocket.accept()
    print("🎙️ Twilio stream connected")

    transcript_buffer = ""
    processing_lock = asyncio.Lock()
    pending_task = None

    session_id = None
    phone_number = None

    # ── Barge-in state ──
    is_speaking = False
    barge_in_event = asyncio.Event()

    # ── Dedup: avoid processing the same text twice ──
    last_processed_text = ""

    # ── Connection state flag (set to False on stop/disconnect) ──
    ws_alive = True

    async def safe_ws_send(payload_dict: dict):
        """Send JSON to Twilio WebSocket. Returns False if connection is dead."""
        nonlocal ws_alive
        if not ws_alive:
            return False
        if websocket.client_state != WebSocketState.CONNECTED:
            ws_alive = False
            return False
        try:
            await websocket.send_text(json.dumps(payload_dict))
            return True
        except Exception as e:
            print(f"⚠️ WebSocket send failed (connection closed): {e}")
            ws_alive = False
            return False

    try:
        async with websockets.connect(
            DEEPGRAM_URL,
            additional_headers={"Authorization": f"Token {DEEPGRAM_API_KEY}"}
        ) as dg_socket:

            print("🧠 Deepgram connection established")

            async def send_clear_audio():
                """Send Twilio 'clear' event to stop any queued/playing audio."""
                nonlocal is_speaking
                if session_id:
                    await safe_ws_send({
                        "event": "clear",
                        "streamSid": session_id
                    })
                is_speaking = False

            async def stream_audio(ai_text: str):
                """Stream TTS audio to Twilio. Checks for barge-in at every chunk."""
                nonlocal is_speaking
                if not session_id or not ws_alive:
                    return

                is_speaking = True
                barge_in_event.clear()
                buffer = b""

                try:
                    async for chunk in stream_speech(ai_text):
                        if barge_in_event.is_set() or not ws_alive:
                            print("🛑 Barge-in: stopping TTS mid-stream")
                            await send_clear_audio()
                            return

                        buffer += chunk

                        while len(buffer) >= 160:
                            if not ws_alive:
                                is_speaking = False
                                return
                            if barge_in_event.is_set():
                                await send_clear_audio()
                                return

                            frame = buffer[:160]
                            buffer = buffer[160:]
                            payload = base64.b64encode(frame).decode("utf-8")

                            sent = await safe_ws_send({
                                "event": "media",
                                "streamSid": session_id,
                                "media": {"payload": payload}
                            })
                            if not sent:
                                is_speaking = False
                                return
                            await asyncio.sleep(0.018)

                    # Flush remaining bytes
                    if buffer and ws_alive and not barge_in_event.is_set():
                        frame = buffer.ljust(160, b"\x00")
                        payload = base64.b64encode(frame).decode("utf-8")
                        await safe_ws_send({
                            "event": "media",
                            "streamSid": session_id,
                            "media": {"payload": payload}
                        })

                except Exception as e:
                    print("❌ TTS Streaming Error:", e)
                finally:
                    is_speaking = False

            async def process_buffered_speech():
                """Process the accumulated transcript buffer. Dedup-safe."""
                nonlocal transcript_buffer, last_processed_text

                async with processing_lock:
                    final_text = transcript_buffer.strip()
                    if not final_text:
                        return

                    # ── Dedup: skip if we already processed this exact text ──
                    if final_text == last_processed_text:
                        print(f"⏭️ Dedup: skipping already-processed text")
                        transcript_buffer = ""
                        return

                    transcript_buffer = ""
                    last_processed_text = final_text

                    print("🧠 FINAL USER INPUT:", final_text)

                    if not phone_number:
                        print("⚠️ No phone number yet")
                        return

                    ai_response = await handle_conversation(final_text, phone_number)
                    print("🤖 AI:", ai_response)

                    from app.services.session_service import add_to_history
                    add_to_history(phone_number, "agent", ai_response)

                    if ws_alive:
                        await stream_audio(ai_response)

            async def schedule_processing():
                """Short debounce then process. Catches rapid-fire speech_finals."""
                try:
                    await asyncio.sleep(SPEECH_FINAL_DEBOUNCE)
                    await process_buffered_speech()
                except asyncio.CancelledError:
                    pass  # New speech arrived, timer reset

            async def receive_transcripts():
                nonlocal transcript_buffer, pending_task

                try:
                    async for message in dg_socket:
                        data = json.loads(message)
                        msg_type = data.get("type", "")

                        # ── UtteranceEnd: safety-net flush (immediate) ──
                        if msg_type == "UtteranceEnd":
                            print("🔇 Deepgram UtteranceEnd detected")
                            if transcript_buffer.strip():
                                if pending_task and not pending_task.done():
                                    pending_task.cancel()
                                await process_buffered_speech()
                            continue

                        if "channel" not in data or not isinstance(data["channel"], dict):
                            continue

                        transcript = data["channel"]["alternatives"][0]["transcript"]
                        is_final = data.get("is_final", False)
                        speech_final = data.get("speech_final", False)

                        if not transcript.strip():
                            continue

                        # ── Barge-in: user spoke while TTS playing ──
                        if is_speaking and transcript.strip():
                            print("🛑 Barge-in detected! Stopping AI speech")
                            barge_in_event.set()
                            await send_clear_audio()

                        print(f"📝 Transcript ({'FINAL' if is_final else 'interim'}"
                              f"{' [SPEECH_FINAL]' if speech_final else ''}): {transcript}")

                        # Only accumulate FINAL transcripts
                        if is_final:
                            transcript_buffer += " " + transcript

                            # ── speech_final → short debounce then process ──
                            if speech_final:
                                if pending_task and not pending_task.done():
                                    pending_task.cancel()
                                pending_task = asyncio.create_task(schedule_processing())

                except Exception as e:
                    print("❌ Deepgram receive error:", e)

            asyncio.create_task(receive_transcripts())

            # ── Main loop: forward Twilio audio → Deepgram ──
            while True:
                try:
                    message = await websocket.receive_text()
                    data = json.loads(message)
                    event = data.get("event")

                    if event == "media":
                        audio_payload = data["media"]["payload"]
                        audio_bytes = base64.b64decode(audio_payload)
                        await dg_socket.send(audio_bytes)

                    elif event == "start":
                        print("▶️ Twilio stream started")
                        session_id = data["start"]["streamSid"]
                        custom_params = data["start"].get("customParameters", {})
                        phone_number = custom_params.get("callerPhone", data["start"].get("callSid"))
                        print(f"🆔 Session: {session_id}")
                        print(f"📞 Phone: {phone_number}")

                        try:
                            from app.services.customer_service import get_or_create_customer
                            from app.services.session_service import get_session
                            from app.utils.name_utils import is_valid_name
                            customer = await asyncio.to_thread(get_or_create_customer, phone_number)
                            print(f"👤 Customer: {customer}")

                            # Pre-populate session with known customer name (only if valid)
                            if customer and customer.name and is_valid_name(customer.name):
                                session = get_session(phone_number)
                                session["name"] = customer.name
                                session["db_customer_name"] = customer.name
                                print(f"✅ Returning customer: {customer.name}")
                            elif customer and customer.name:
                                print(f"⚠️ Invalid name in DB rejected: '{customer.name}'")
                        except Exception as e:
                            print(f"⚠️ Customer lookup error: {e}")

                    elif event == "stop":
                        print("⏹️ Twilio stream stopped")
                        ws_alive = False
                        break

                except WebSocketDisconnect:
                    print("📞 Caller disconnected")
                    ws_alive = False
                    break

    except Exception as e:
        print("❌ Stream error:", e)
    finally:
        ws_alive = False
        print("🔌 Closing audio stream")