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

from app.services.session_service import get_session, add_to_history
from app.services.tts_service import stream_speech
from app.services.llm_service import generate_ai_response_stream, parse_dual_output
from app.services.conversation_service import handle_state_update, pre_extract, compute_directive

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
# TUNING CONSTANTS
# ─────────────────────────────────────────────────────────
DEBOUNCE_SHORT_INPUT = 0.9   # for <=2 words
DEBOUNCE_NORMAL_INPUT = 0.5  # for >=3 words
MIN_BARGE_IN_WORDS = 3
MIN_BARGE_IN_TTS_MS = 300
MIN_CONFIDENCE = 0.75        # raised from 0.7 to reject more noise
DEDUP_SIMILARITY = 0.92
MIN_INPUT_LENGTH = 2         # reject single-char garbage


def _text_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _word_count(text: str) -> int:
    return len([w for w in text.split() if len(w) > 1])


def _get_debounce_for(text: str) -> float:
    wc = _word_count(text)
    return DEBOUNCE_SHORT_INPUT if wc <= 2 else DEBOUNCE_NORMAL_INPUT


async def audio_stream(websocket: WebSocket):
    await websocket.accept()
    print("--- Twilio stream connected ---")

    # ── SESSION STATE ──
    session_id = None
    phone_number = None
    call_start_time = time.time()
    call_status = "Success"
    ws_alive = True

    # ── CONCURRENCY & FLOW CONTROL ──
    current_turn_task = None
    tts_queue = asyncio.Queue()
    last_spoken_hash = None
    processing_lock = asyncio.Lock()
    
    # ── STT BUFFERING ──
    transcript_buffer = ""
    last_processed_text = ""
    
    async def safe_ws_send(payload_dict: dict):
        nonlocal ws_alive
        if not ws_alive or websocket.client_state != WebSocketState.CONNECTED:
            ws_alive = False
            return False
        try:
            await websocket.send_text(json.dumps(payload_dict))
            return True
        except Exception as e:
            print(f"[WARN] WS send failed: {e}")
            ws_alive = False
            return False

    async def send_clear_audio():
        if session_id:
            await safe_ws_send({"event": "clear", "streamSid": session_id})
        # Cancel any active TTS streaming
        nonlocal current_turn_task
        if current_turn_task:
            current_turn_task.cancel()
        # Clear TTS queue
        while not tts_queue.empty():
            try:
                tts_queue.get_nowait()
                tts_queue.task_done()
            except asyncio.QueueEmpty:
                break

    # ── TTS WORKER (Single Source of Truth) ──
    async def tts_worker():
        nonlocal last_spoken_hash
        while ws_alive:
            try:
                sentence = await tts_queue.get()
                
                # Deduplication
                msg_hash = hash(sentence)
                if msg_hash == last_spoken_hash:
                    tts_queue.task_done()
                    continue
                last_spoken_hash = msg_hash

                print(f"[TTS] Speaking: {sentence[:50]}...")
                sent_start = time.monotonic()
                first_chunk = True

                async for audio_chunk in stream_speech(sentence):
                    if not ws_alive: break
                    if first_chunk:
                        latency = (time.monotonic() - sent_start) * 1000
                        print(f"[TTS] Latency: {latency:.0f}ms")
                        first_chunk = False
                    
                    payload = base64.b64encode(audio_chunk).decode("utf-8")
                    await safe_ws_send({
                        "event": "media",
                        "streamSid": session_id,
                        "media": {"payload": payload}
                    })
                
                tts_queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"[ERROR] TTS Worker: {e}")

    asyncio.create_task(tts_worker())

    # ── CORE PIPELINE ──
    async def run_pipeline(user_text: str, is_initial: bool = False):
        nonlocal current_turn_task
        async with processing_lock:
            if not session_id or not phone_number: return
            
            session = get_session(phone_number)
            
            # Initial greeting doesn't count as user turn
            if not is_initial:
                add_to_history(phone_number, "user", user_text)
                pre_extract(user_text, session)
            
            directive = compute_directive(session)
            print(f"[FLOW] Directive: {directive[:80]}...")
            
            full_response = ""
            current_sentence = ""
            
            print(f"[LLM] Streaming...")
            try:
                async for token in generate_ai_response_stream(user_text, session, directive):
                    full_response += token
                    
                    # Heuristic to separate MESSAGE from STATE during stream
                    if "STATE:" in full_response:
                        break
                    
                    current_sentence += token
                    # Sentence-based chunking for natural speech
                    if any(p in token for p in [".", "?", "!", "\n"]):
                        clean_sentence = current_sentence.replace("MESSAGE:", "").strip()
                        if len(clean_sentence) > 2:
                            await tts_queue.put(clean_sentence)
                        current_sentence = ""

                # Final flush
                if "STATE:" not in full_response:
                    clean_sentence = current_sentence.replace("MESSAGE:", "").strip()
                    if len(clean_sentence) > 2:
                        await tts_queue.put(clean_sentence)

                # Wait for stream completion before logic
                msg_text, state_data = parse_dual_output(full_response)
                await handle_state_update(phone_number, state_data, msg_text)
                
            except asyncio.CancelledError:
                print("[FLOW] Pipeline cancelled")
            except Exception as e:
                print(f"[ERROR] Pipeline: {e}")

    # ── STT HANDLER (Strict Confidence & Finality) ──
    async def receive_transcripts():
        nonlocal current_turn_task
        try:
            async for message in dg_socket:
                if not ws_alive: break
                
                try:
                    data = json.loads(message)
                    
                    if not isinstance(data, dict):
                        continue

                    # Support both 'channel' and 'channels' (some Deepgram versions vary)
                    channel = data.get("channel")
                    if not channel and "channels" in data:
                        channel = data["channels"][0]
                    
                    if not channel or "alternatives" not in channel:
                        continue
                    
                    alt = channel["alternatives"][0]
                    transcript = alt.get("transcript", "").strip()
                    confidence = alt.get("confidence", 0.0)
                    is_final = data.get("is_final", False)

                    if not transcript: continue

                    # RULE: Trigger only on high-confidence final speech
                    if is_final and confidence >= 0.8:
                        print(f"[STT] Final ({confidence:.2f}): {transcript}")
                        
                        # Barge-in: immediately stop talking
                        await send_clear_audio()
                        
                        # Debounce to ensure stability
                        await asyncio.sleep(0.3)
                        
                        if current_turn_task and not current_turn_task.done():
                            current_turn_task.cancel()
                        current_turn_task = asyncio.create_task(run_pipeline(transcript))
                        
                except Exception as msg_err:
                    print(f"[WARN] STT message process error: {msg_err}")
                    continue
                
        except Exception as e:
            if ws_alive:
                print(f"[ERROR] STT Handler: {e}")

    # ── MAIN LOOP (Twilio Bridge) ──
    try:
        async with websockets.connect(
            DEEPGRAM_URL,
            additional_headers={"Authorization": f"Token {DEEPGRAM_API_KEY}"}
        ) as dg_socket:
            
            asyncio.create_task(receive_transcripts())
            
            while ws_alive:
                try:
                    message = await websocket.receive_text()
                    data = json.loads(message)
                    event = data.get("event")

                    if event == "media":
                        payload = base64.b64decode(data["media"]["payload"])
                        await dg_socket.send(payload)
                    
                    elif event == "start":
                        session_id = data["start"]["streamSid"]
                        params = data["start"].get("customParameters", {})
                        phone_number = params.get("callerPhone", data["start"].get("callSid"))
                        print(f"--- Session Started: {session_id} | Phone: {phone_number} ---")
                        
                        # Initial prompt (triggers greeting)
                        current_turn_task = asyncio.create_task(run_pipeline("new call", is_initial=True))

                    elif event == "stop":
                        print("--- Session Stopped ---")
                        ws_alive = False
                        break
                except WebSocketDisconnect:
                    ws_alive = False
                    break
                except Exception as e:
                    print(f"[ERROR] Main Loop: {e}")
                    ws_alive = False
                    break

    except Exception as e:
        print("[ERROR] Stream:", e)
        call_status = "Failed"
    finally:
        ws_alive = False
        print("--- Closing audio stream ---")
        if phone_number:
            try:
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
                print(f"[WARN] Failed to save call log: {ex}")