import json
import base64
import os
import asyncio
import time
import websockets
from difflib import SequenceMatcher

from dotenv import load_dotenv
from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.services.tts_service import stream_speech
from app.services.conversation_service import handle_conversation

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

DEEPGRAM_URL = (
    "wss://api.deepgram.com/v1/listen"
    "?model=nova-2"
    "&encoding=mulaw"
    "&sample_rate=8000"
    "&interim_results=true"
    "&utterance_end_ms=1000"
    "&vad_events=true"
    "&no_delay=true"
)

# ─────────────────────────────────────────────────────────
# DYNAMIC DEBOUNCE SETTINGS
#
# Short inputs (1-2 words like "today", "2pm") get a longer
# window to catch follow-up speech. Normal sentences get a
# shorter window for responsiveness.
# ─────────────────────────────────────────────────────────
DEBOUNCE_SHORT_INPUT = 0.9   # 0.9s for ≤2 words
DEBOUNCE_NORMAL_INPUT = 0.5  # 0.5s for ≥3 words

# ── Barge-in thresholds ──
MIN_BARGE_IN_WORDS = 3       # Must be ≥3 real words
MIN_BARGE_IN_TTS_MS = 300    # Agent must have been speaking ≥300ms

# ── Confidence threshold ──
MIN_CONFIDENCE = 0.7         # Ignore transcripts below this

# ── Similarity threshold for dedup ──
DEDUP_SIMILARITY = 0.92      # SequenceMatcher ratio


def _text_similarity(a: str, b: str) -> float:
    """Quick similarity ratio between two strings."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _word_count(text: str) -> int:
    """Count real words (len > 1 char to skip 'a', noise)."""
    return len([w for w in text.split() if len(w) > 1])


def _get_debounce_for(text: str) -> float:
    """Dynamic debounce: longer for short inputs, shorter for sentences."""
    wc = _word_count(text)
    if wc <= 2:
        return DEBOUNCE_SHORT_INPUT
    return DEBOUNCE_NORMAL_INPUT


async def audio_stream(websocket: WebSocket):
    await websocket.accept()
    print("🎙️ Twilio stream connected")

    transcript_buffer = ""
    processing_lock = asyncio.Lock()
    pending_task = None

    session_id = None
    phone_number = None
    call_start_time = time.time()
    call_status = "Success"

    # ── Barge-in state ──
    is_speaking = False
    tts_start_time = 0.0      # monotonic timestamp when TTS started
    barge_in_event = asyncio.Event()

    # ── Dedup: avoid processing the same/similar text twice ──
    last_processed_text = ""

    # ── Connection state flag ──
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
            print(f"⚠️ WebSocket send failed: {e}")
            ws_alive = False
            return False
    
    if not DEEPGRAM_API_KEY or len(DEEPGRAM_API_KEY) < 30:
        print(f"⚠️ WARNING: DEEPGRAM_API_KEY looks invalid or too short ({len(DEEPGRAM_API_KEY) if DEEPGRAM_API_KEY else 0} chars)")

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
                """
                Stream TTS audio to Twilio. Splits text into sentences 
                for ultra-low latency start.
                """
                nonlocal is_speaking, tts_start_time
                if not session_id or not ws_alive:
                    return

                import re
                # Split by sentence-ending punctuation (recursive chunking for latency)
                sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', ai_text) if s.strip()]
                if not sentences:
                    sentences = [ai_text]

                is_speaking = True
                total_tts_start = time.monotonic()
                barge_in_event.clear()
                
                print(f"🚀 TTS [Orchestration] starting for {len(sentences)} sentences")

                try:
                    for sentence in sentences:
                        if barge_in_event.is_set() or not ws_alive:
                            break
                            
                        # start_time of this specific sentence
                        sent_start = time.monotonic()
                        first_chunk_of_sentence = True
                        
                        async for chunk in stream_speech(sentence):
                            if barge_in_event.is_set() or not ws_alive:
                                print("🛑 Barge-in: stopping TTS mid-stream")
                                await send_clear_audio()
                                return

                            if first_chunk_of_sentence:
                                # This is where we measure the <300ms goal
                                sent_latency = (time.monotonic() - sent_start) * 1000
                                print(f"⏱️ TTS [First Audio heard] for sentence in {sent_latency:.0f}ms")
                                first_chunk_of_sentence = False

                            # Convert to base64 and send
                            # Twilio expects 160 or 320 byte chunks of mu-law
                            # We yield chunks from stream_speech
                            payload = base64.b64encode(chunk).decode("utf-8")
                            sent = await safe_ws_send({
                                "event": "media",
                                "streamSid": session_id,
                                "media": {"payload": payload}
                            })
                            
                            if not sent:
                                return

                            # Brief sleep to pace the stream if chunks are too large/fast
                            # 320 bytes of mu-law = 40ms of audio
                            await asyncio.sleep(0.01)

                    print(f"✅ TTS [Orchestration Complete] Total Time: {(time.monotonic() - total_tts_start)*1000:.0f}ms")

                except Exception as e:
                    print("❌ TTS Orchestration Error:", e)
                finally:
                    is_speaking = False

            async def process_buffered_speech():
                """Process the accumulated transcript buffer. Similarity-dedup safe."""
                nonlocal transcript_buffer, last_processed_text

                async with processing_lock:
                    final_text = transcript_buffer.strip()
                    if not final_text:
                        return

                    # ── Similarity dedup ──
                    similarity = _text_similarity(final_text, last_processed_text)
                    if similarity > DEDUP_SIMILARITY:
                        print(f"⏭️ Dedup: skipping (similarity={similarity:.2f})")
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
                """Dynamic debounce then process."""
                try:
                    debounce = _get_debounce_for(transcript_buffer)
                    await asyncio.sleep(debounce)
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

                        alt = data["channel"]["alternatives"][0]
                        transcript = alt["transcript"]
                        confidence = alt.get("confidence", 1.0)
                        is_final = data.get("is_final", False)
                        speech_final = data.get("speech_final", False)

                        if not transcript.strip():
                            continue

                        # ── Confidence filter: skip low-quality transcripts ──
                        if is_final and confidence < MIN_CONFIDENCE:
                            print(f"🔇 Low confidence ({confidence:.2f}), ignoring: {transcript}")
                            continue

                        # ── Confident barge-in ──
                        if is_speaking and speech_final:
                            word_count = _word_count(transcript)
                            tts_elapsed_ms = (time.monotonic() - tts_start_time) * 1000

                            if word_count >= MIN_BARGE_IN_WORDS and tts_elapsed_ms >= MIN_BARGE_IN_TTS_MS:
                                print(f"🛑 Barge-in: {word_count} words, TTS={tts_elapsed_ms:.0f}ms")
                                barge_in_event.set()
                                await send_clear_audio()

                        print(f"📝 Transcript ({'FINAL' if is_final else 'interim'}"
                              f"{' [SPEECH_FINAL]' if speech_final else ''}"
                              f" conf={confidence:.2f}): {transcript}")

                        # Only accumulate FINAL transcripts
                        if is_final:
                            transcript_buffer += " " + transcript

                            # ── speech_final → dynamic debounce then process ──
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
        call_status = "Failed"
    finally:
        ws_alive = False
        print("🔌 Closing audio stream")
        if phone_number:
            try:
                from app.services.session_service import get_session
                from app.config.database import SessionLocal
                from app.services.call_service import save_call_log

                duration = int(time.time() - call_start_time)
                sess = get_session(phone_number)
                history = sess.get("history", [])
                transcript_text = "\n".join([f"{h['role']}: {h['text']}" for h in history])
                intent = sess.get("last_intent") or "Unknown"

                db = SessionLocal()
                try:
                    save_call_log(db, phone_number, duration, intent, call_status, transcript_text)
                finally:
                    db.close()
            except Exception as ex:
                print(f"⚠️ Failed to save call log: {ex}")