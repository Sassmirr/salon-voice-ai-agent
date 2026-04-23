import asyncio
import json
import re
from datetime import timedelta
from difflib import get_close_matches
from app.services.session_service import get_session, reset_session, add_to_history
from app.services.appointment_service import (
    create_appointment,
    cancel_specific_appointment,
    get_user_appointments,
    is_slot_available,
)
from app.services.service_service import get_service_by_name, get_all_services
from app.services.sms_service import send_booking_sms, send_cancellation_sms
from app.utils.datetime_utils import normalize_date, normalize_time, clean_value, now_ist
from app.utils.slot_utils import (
    is_valid_datetime, format_time_spoken, format_date_spoken,
    OPENING_TIME, LAST_BOOKING_TIME,
)


# ─────────────────────────────────────────────────────────
# KNOWN SERVICES
# ─────────────────────────────────────────────────────────
# Dynamically updated from DB
KNOWN_SERVICES = set()
SERVICE_ALIASES = {
    "headcut": "haircut", "hair cut": "haircut", "harecut": "haircut",
    "cut": "haircut", "trim": "haircut",
    "facials": "facial", "face": "facial", "face treatment": "facial",
    "spa": "hair spa", "head spa": "hair spa", "hair treatment": "hair spa",
    "color": "hair color", "haircolour": "hair color", "coloring": "hair color",
}

_AFFIRM = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "book it",
           "confirm", "go ahead", "do it", "absolutely", "correct", "right",
           "please", "book", "yes please"}

_DENY = {"no", "nope", "nah", "cancel", "never mind", "not now", "wait"}


from enum import Enum

class ConversationState(Enum):
    INIT = "INIT"
    ASK_SERVICE = "ASK_SERVICE"
    ASK_DATE = "ASK_DATE"
    ASK_TIME = "ASK_TIME"
    CONFIRM = "CONFIRM"
    COMPLETE = "COMPLETE"


SALON_HOURS = f"{format_time_spoken(OPENING_TIME)} to {format_time_spoken(LAST_BOOKING_TIME)}"
SALON_ADDRESS = "123 MG Road, Near City Mall, Mumbai 400001"


# ─────────────────────────────────────────────────────────
# PRE-EXTRACT: Fast rule-based entity extraction
#
# Runs BEFORE the LLM to update session state immediately.
# Makes the directive accurate and reduces LLM burden.
# The LLM still extracts — this just catches the obvious.
# ─────────────────────────────────────────────────────────
def pre_extract(user_text: str, session: dict):
    """Fast, rule-based extraction. Updates session in-place."""
    text_lower = user_text.lower().strip()

    # ── Service detection (only if not already set) ──
    if not session.get("service"):
        matched_service = _match_service(text_lower)
        if matched_service:
            session["service"] = matched_service
            print(f"[PRE] Service: {matched_service}")

    # ── Date detection (only if not already set) ──
    if not session.get("date"):
        parsed_date = _extract_date(text_lower)
        if parsed_date:
            session["date"] = str(parsed_date)
            print(f"[PRE] Date: {session['date']}")

    # ── Time detection (only if not already set) ──
    if not session.get("time"):
        parsed_time = _extract_time(text_lower)
        if parsed_time:
            session["time"] = str(parsed_time)
            print(f"[PRE] Time: {session['time']}")

    # ── Confirmation (only when all booking fields are filled) ──
    all_filled = all(session.get(k) for k in ["service", "date", "time", "name"])
    if all_filled and not session.get("confirmed"):
        words = set(text_lower.split())
        if words & _AFFIRM:
            session["confirmed"] = True
            print("[PRE] Confirmed: True")
    
    # ── Denial detection (reset confirmation) ──
    if session.get("confirmed"):
        words = set(text_lower.split())
        if words & _DENY:
            session["confirmed"] = False
            print("[PRE] Denied: resetting confirmation")


def _match_service(text_lower: str) -> str | None:
    """Match service from user text using exact, alias, and fuzzy matching."""
    # Ensure KNOWN_SERVICES is populated
    global KNOWN_SERVICES
    if not KNOWN_SERVICES:
        from app.services.service_service import get_all_services
        all_svc = get_all_services()
        KNOWN_SERVICES = {s.name.lower() for s in all_svc}

    # Normalize text: remove spaces for some comparisons
    text_no_space = text_lower.replace(" ", "")

    # 1. Exact or Alias match (check aliases first as they are more specific)
    for alias, canonical in SERVICE_ALIASES.items():
        if alias in text_lower or alias.replace(" ", "") in text_no_space:
            return canonical

    for svc in KNOWN_SERVICES:
        if svc in text_lower or svc.replace(" ", "") in text_no_space:
            return svc

    # 2. Fuzzy match
    words = text_lower.split()
    search_list = list(KNOWN_SERVICES) + list(SERVICE_ALIASES.keys())
    for word in words:
        if len(word) < 4:
            continue
        matches = get_close_matches(word, search_list, n=1, cutoff=0.65)
        if matches:
            hit = matches[0]
            return SERVICE_ALIASES.get(hit, hit) if hit in SERVICE_ALIASES else hit

    return None


def _extract_date(text_lower: str):
    """Extract date from common patterns. Returns date object or None."""
    if "today" in text_lower:
        return now_ist().date()
    if "tomorrow" in text_lower:
        return (now_ist() + timedelta(days=1)).date()
    if "day after" in text_lower:
        return (now_ist() + timedelta(days=2)).date()
    # For more complex dates (e.g., "april 15", "next monday"), use dateparser
    # but only on short fragments to avoid false positives
    date_patterns = re.findall(r'\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday'
                               r'|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may'
                               r'|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?'
                               r'|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b'
                               r'(?:\s+\d{1,2})?', text_lower)
    for frag in date_patterns:
        parsed = normalize_date(frag.strip())
        if parsed:
            return parsed
    return None


def _extract_time(text_lower: str):
    """Extract time from common patterns. Returns time object or None."""
    from datetime import time as dt_time

    # ── Word-to-number mapping for spoken times ──
    WORD_NUMS = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12,
    }
    WORD_MINS = {
        "ten": 10, "fifteen": 15, "twenty": 20, "twenty five": 25,
        "thirty": 30, "thirty five": 35, "forty": 40, "forty five": 45,
        "fifty": 50, "fifty five": 55,
        "o'clock": 0, "o clock": 0, "oclock": 0,
    }

    # 1. Digit-based: "3 pm", "10:30 am", "4pm"
    match = re.search(r'(\d{1,2})\s*(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)', text_lower)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        period = match.group(3).replace(".", "")
        if period == "pm" and hour != 12:
            hour += 12
        elif period == "am" and hour == 12:
            hour = 0
        return dt_time(hour, minute)

    # 2. Word-based: "seven thirty pm", "five pm", "eleven forty five am"
    #    Build pattern: (hour_word) (optional minute_word) (am|pm)
    hour_words = "|".join(WORD_NUMS.keys())
    min_words = "|".join(sorted(WORD_MINS.keys(), key=len, reverse=True))
    word_pattern = rf'\b({hour_words})\s+({min_words})?\s*(am|pm|a\.m\.|p\.m\.)\b'
    match = re.search(word_pattern, text_lower)
    if match:
        hour = WORD_NUMS.get(match.group(1), 0)
        minute = WORD_MINS.get(match.group(2), 0) if match.group(2) else 0
        period = match.group(3).replace(".", "")
        if period == "pm" and hour != 12:
            hour += 12
        elif period == "am" and hour == 12:
            hour = 0
        return dt_time(hour, minute)

    # 3. Word hour only with am/pm: "seven pm" (no minute word)
    word_only_pattern = rf'\b({hour_words})\s+(am|pm|a\.m\.|p\.m\.)\b'
    match = re.search(word_only_pattern, text_lower)
    if match:
        hour = WORD_NUMS.get(match.group(1), 0)
        period = match.group(2).replace(".", "")
        if period == "pm" and hour != 12:
            hour += 12
        elif period == "am" and hour == 12:
            hour = 0
        return dt_time(hour, 0)

    return None


# ─────────────────────────────────────────────────────────
# COMPUTE DIRECTIVE: Backend decides the LLM's response
#
# This is the BRAIN of the conversation. It examines the
# session state and returns a specific instruction that
# tells the LLM exactly what to say. The LLM can't go
# off-script because the directive is precise.
# ─────────────────────────────────────────────────────────
def get_next_state(session: dict) -> ConversationState:
    """Deterministic FSM transition logic."""
    if not session.get("service"):
        return ConversationState.ASK_SERVICE
    if not session.get("date"):
        return ConversationState.ASK_DATE
    if not session.get("time"):
        return ConversationState.ASK_TIME
    if not session.get("confirmed"):
        return ConversationState.CONFIRM
    return ConversationState.COMPLETE


def compute_directive(session: dict) -> str:
    """Returns a specific instruction for the LLM based on FSM state."""
    state_val = session.get("state", ConversationState.INIT.value)
    state = ConversationState(state_val)

    # ── Handle Guidance / Error first ──
    last_error = session.pop("last_error", None)
    if last_error:
        return f"The previous request had an issue: {last_error}. Gently explain this and guide them."

    current_fsm_state = get_next_state(session)
    session["state"] = current_fsm_state.value

    name = session.get("name")
    service = session.get("service")
    date_str = session.get("date")
    time_str = session.get("time")
    
    # Format date/time for spoken output
    date_spoken = ""
    time_spoken = ""
    if date_str:
        d = normalize_date(date_str)
        date_spoken = format_date_spoken(d) if d else date_str
    if time_str:
        t = normalize_time(time_str)
        time_spoken = format_time_spoken(t) if t else time_str

    # ── INIT (Greeting only once) ──
    if state == ConversationState.INIT:
        from app.services.service_service import get_all_services
        available_svc = ", ".join([s.name for s in get_all_services()])
        greeting = f"Welcome back, {name}! " if name else "Welcome to Samir's Salon! "
        return f"{greeting}Ask what service they'd like today. We offer: {available_svc}."

    # ── ASK_SERVICE ──
    if current_fsm_state == ConversationState.ASK_SERVICE:
        from app.services.service_service import get_all_services
        available_svc = ", ".join([s.name for s in get_all_services()])
        return f"They haven't picked a service. Ask what they'd like. Available services: {available_svc}."

    # ── ASK_DATE ──
    if current_fsm_state == ConversationState.ASK_DATE:
        return f"They want a {service}. Ask which date works for them (today, tomorrow, or a specific day)."

    # ── ASK_TIME ──
    if current_fsm_state == ConversationState.ASK_TIME:
        return (
            f"They want a {service} on {date_spoken}. Ask what time they'd like to come in. "
            f"Remind them we have hourly slots from {SALON_HOURS}."
        )

    # ── CONFIRM ──
    if current_fsm_state == ConversationState.CONFIRM:
        return (
            f"All details ready: {service} on {date_spoken} at {time_spoken}. "
            f"Ask for their final confirmation to book it."
        )

    # ── COMPLETE ──
    if current_fsm_state == ConversationState.COMPLETE:
        return (
            f"The {service} is successfully booked for {date_spoken} at {time_spoken}. "
            f"Say 'You're all set!' and ask if there's anything else."
        )

    return "Help the customer with their request."


# ─────────────────────────────────────────────────────────
# GATEKEEPER: handle_state_update
#
# The backend is the FINAL AUTHORITY. After the LLM
# generates a response + state, this function validates
# and executes actions against the real database.
# ─────────────────────────────────────────────────────────
async def handle_state_update(phone_number: str, suggested_state: dict, message: str):
    """
    1. Logs the agent response to history.
    2. Merges LLM-extracted state with session (LLM may catch things pre_extract missed).
    3. Validates against DB.
    4. Executes booking/cancellation if conditions met.
    """
    session = get_session(phone_number)

    # ── 1. LOG ──
    add_to_history(phone_number, "agent", message)
    session["last_intent"] = suggested_state.get("intent")

    # ── 2. MERGE LLM-EXTRACTED STATE ──
    # LLM extraction acts as a secondary layer. 
    # We prioritize session data but allow updates if user changes mind.
    llm_service = clean_value(suggested_state.get("service"))
    llm_date = clean_value(suggested_state.get("date"))
    llm_time = clean_value(suggested_state.get("time"))
    llm_name = clean_value(suggested_state.get("name"))
    llm_confirmed = suggested_state.get("confirmed", False)
    intent = suggested_state.get("intent")

    # Service: validate and update
    if llm_service:
        svc_lower = llm_service.lower().strip()
        validated = _match_service(svc_lower) or svc_lower
        db_check = await asyncio.to_thread(get_service_by_name, validated)
        if db_check:
            if session.get("service") != validated:
                session["service"] = validated
                print(f"[GATE] Service updated: {validated}")
        elif intent == "booking":
            session["last_error"] = f"We don't offer '{llm_service}'. We only have haircut, facial, and hair spa."

    # Date: normalize and validate
    if llm_date and not session.get("date"):
        norm = normalize_date(llm_date)
        if norm:
            session["date"] = str(norm)
            print(f"[GATE] LLM date accepted: {norm}")

    # Time: normalize and validate
    if llm_time and not session.get("time"):
        norm = normalize_time(llm_time)
        if norm:
            session["time"] = str(norm)
            print(f"[GATE] LLM time accepted: {norm}")

    # Name: only update if session doesn't already have one (DB name takes priority)
    if llm_name and not session.get("name"):
        session["name"] = llm_name
        print(f"[GATE] LLM name accepted: {llm_name}")

    # Confirmed: only accept if all fields are actually filled
    if llm_confirmed and not session.get("confirmed"):
        if all(session.get(k) for k in ["service", "date", "time", "name"]):
            session["confirmed"] = True
            print("[GATE] LLM confirmed accepted")

    # ── 3. VALIDATE DATE/TIME ──
    s_date = session.get("date")
    s_time = session.get("time")
    s_service = session.get("service")

    if s_date and s_time and s_service:
        norm_date = normalize_date(s_date)
        norm_time = normalize_time(s_time)
        if norm_date and norm_time:
            is_valid, error = is_valid_datetime(norm_date, norm_time)
            if not is_valid:
                print(f"[GATE] Invalid datetime: {error}")
                session["last_error"] = error
                session["time"] = None  # Force re-ask
                return
            available = await asyncio.to_thread(is_slot_available, norm_date, norm_time, s_service)
            if not available:
                error = f"I'm sorry, but that slot on {format_date_spoken(norm_date)} at {format_time_spoken(norm_time)} is already taken. What other time works?"
                print(f"[GATE] Slot unavailable")
                session["last_error"] = error
                session["time"] = None
                return

    # ── 4. EXECUTE BOOKING ──
    if session.get("confirmed") and all(session.get(k) for k in ["service", "date", "time", "name"]):
        norm_date = normalize_date(session["date"])
        norm_time = normalize_time(session["time"])
        if norm_date and norm_time:
            try:
                appt = await create_appointment({
                    "service": session["service"],
                    "date": norm_date,
                    "time": norm_time,
                    "name": session["name"],
                    "phone_number": phone_number,
                    "source": "voice"
                })
                print(f"[BOOKING] Created: {appt}")
                asyncio.create_task(send_booking_sms(phone_number, appt))
                reset_session(phone_number)
                return
            except Exception as e:
                print(f"[ERROR] Booking failed: {e}")

    # ── 5. EXECUTE CANCELLATION ──
    intent = suggested_state.get("intent")
    if intent == "cancellation":
        existing = await asyncio.to_thread(get_user_appointments, phone_number)
        if existing and llm_confirmed:
            appt = existing[0]
            try:
                await cancel_specific_appointment(phone_number, appt["service"], appt["date"], appt["time"], source="voice")
                asyncio.create_task(send_cancellation_sms(phone_number, appt))
                reset_session(phone_number)
                print(f"[CANCEL] Done: {appt}")
            except Exception as e:
                print(f"[ERROR] Cancel failed: {e}")
            return

    print(f"[STATE] service={session.get('service')}, date={session.get('date')}, "
          f"time={session.get('time')}, name={session.get('name')}, confirmed={session.get('confirmed')}")


# ─────────────────────────────────────────────────────────
# NON-STREAMING COMPAT
# ─────────────────────────────────────────────────────────
async def handle_conversation(user_text: str, phone_number: str) -> str:
    """Non-streaming entry point for /voice webhook compatibility."""
    from app.services.llm_service import generate_ai_response, parse_dual_output

    session = get_session(phone_number)
    add_to_history(phone_number, "user", user_text)

    # Pre-extract before LLM
    pre_extract(user_text, session)
    directive = compute_directive(session)

    full_text = await generate_ai_response(user_text, session, directive)
    message, state_data = parse_dual_output(full_text)
    await handle_state_update(phone_number, state_data, message)

    return message