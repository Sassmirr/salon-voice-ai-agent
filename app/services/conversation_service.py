import asyncio
import re
import random
from app.services.session_service import get_session, reset_session, full_reset_session, add_to_history
from app.services.llm_service import generate_ai_response
from app.services.appointment_service import (
    create_appointment,
    cancel_specific_appointment,
    cancel_all_appointments,
    get_user_appointments,
    is_slot_available,
    get_available_slots
)
from app.services.service_service import get_service_by_name, get_all_services
from app.services.sms_service import send_booking_sms, send_cancellation_sms, send_modification_sms
from app.utils.datetime_utils import normalize_datetime, clean_value
from app.utils.slot_utils import (
    is_valid_datetime,
    format_time_spoken,
    format_date_spoken,
    OPENING_TIME,
    LAST_BOOKING_TIME,
)

# ─────────────────────────────────────────────────────────
# SALON INFO
# ─────────────────────────────────────────────────────────
SALON_NAME = "Samir's Salon"
SALON_ADDRESS = "123 MG Road, Near City Mall, Mumbai 400001"
SALON_HOURS = f"{format_time_spoken(OPENING_TIME)} to {format_time_spoken(LAST_BOOKING_TIME)}"


# ─────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────
def pick(*options):
    return random.choice(options)


def format_slots(slots):
    return ", ".join([format_time_spoken(s) for s in slots[:5]])


def fmt_appointment(appt):
    d = format_date_spoken(appt['date']) if appt.get('date') else 'unknown date'
    t = format_time_spoken(appt['time']) if appt.get('time') else 'unknown time'
    return f"{appt['service']} on {d} at {t}"


def get_services_spoken():
    services = get_all_services()
    if not services:
        return "haircuts, facials, and hair spa treatments"
    names = [s.name for s in services]
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + f", and {names[-1]}"


def get_prices_spoken():
    services = get_all_services()
    if not services:
        return "Please ask our staff for current pricing."
    parts = [f"{s.name} is {s.price} rupees" for s in services]
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + f", and {parts[-1]}"


def get_gender_spoken():
    services = get_all_services()
    if not services:
        return "All our services are available for everyone."
    gender_groups = {}
    for s in services:
        g = getattr(s, 'gender', 'unisex') or 'unisex'
        gender_groups.setdefault(g, []).append(s.name)
    if len(gender_groups) == 1:
        gender = list(gender_groups.keys())[0]
        if gender == "unisex":
            return "All our services are unisex — for both men and women."
        return f"Our services are for {gender} customers."
    parts = []
    for gender, names in gender_groups.items():
        service_list = ", ".join(names)
        if gender == "unisex":
            parts.append(f"{service_list} are for everyone")
        else:
            parts.append(f"{service_list} are for {gender} customers")
    return ". ".join(parts) + "."


def _parse_multi_service(raw_service: str):
    """Split 'haircut and facial' → ('haircut', ['facial'])"""
    if not raw_service:
        return None, []
    parts = re.split(r'\s*(?:,\s*|\s+and\s+|\s*&\s*)\s*', raw_service.strip().lower())
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return None, []
    return parts[0], parts[1:]


# ─────────────────────────────────────────────────────────
# CONTEXT RESOLUTION (runs BEFORE intent routing)
#
# Resolves "same day", "same time" etc. using session state.
# This is a fallback in case the LLM passes through the literal.
# ─────────────────────────────────────────────────────────
_SAME_DATE_PATTERNS = {"same day", "same date", "that day", "that date"}
_SAME_TIME_PATTERNS = {"same time", "that time"}


def _resolve_context(session, raw_date, raw_time):
    """Resolve relative references from session state.
    Returns (resolved_date, resolved_time)."""
    resolved_date = raw_date
    resolved_time = raw_time

    if raw_date and raw_date.lower().strip() in _SAME_DATE_PATTERNS:
        if session.get("date"):
            resolved_date = session["date"]
        else:
            resolved_date = None  # can't resolve — will prompt user

    if raw_time and raw_time.lower().strip() in _SAME_TIME_PATTERNS:
        if session.get("time"):
            resolved_time = session["time"]
        else:
            resolved_time = None

    return resolved_date, resolved_time


# ─────────────────────────────────────────────────────────
# QUERY HANDLER
#
# Only called when intent == "query". Uses broad matching
# so "what did I book" works alongside "any appointments".
# ─────────────────────────────────────────────────────────
_BOOKING_QUERY_PATTERNS = re.compile(
    r'\b(book|booked|booking|bookings|appointment|appointments|scheduled|'
    r'have any|my booking|current|upcoming|existing|what did i|do i have|'
    r'is my|are my|show my|list my|check my)\b', re.IGNORECASE
)

_GENDER_PATTERNS = [
    re.compile(r'\bgender\b', re.IGNORECASE),
    re.compile(r'\bmen\b', re.IGNORECASE),
    re.compile(r'\bwomen\b', re.IGNORECASE),
    re.compile(r'\bmale\b', re.IGNORECASE),
    re.compile(r'\bfemale\b', re.IGNORECASE),
    re.compile(r'\b(boys|girls|ladies|gents|gentlemen|unisex)\b', re.IGNORECASE),
]

_LOCATION_KEYWORDS = ["where", "location", "address", "directions", "find you"]
_HOURS_KEYWORDS = ["hour", "timing", "open", "close"]
_SERVICE_KEYWORDS = ["service", "offer", "do you do", "what can", "provide"]
_PRICE_KEYWORDS = ["price", "cost", "charge", "how much", "rate"]
_AVAIL_KEYWORDS = ["available", "slot", "free"]


def _handle_query(text_lower, normalized, session, phone_number):
    """Route query sub-intents. Order: specific → general → fallback."""

    # 1. Booking query (DB call) — broadest match first
    if _BOOKING_QUERY_PATTERNS.search(text_lower):
        existing = get_user_appointments(phone_number)
        if existing:
            appt_list = ", ".join([fmt_appointment(a) for a in existing])
            return f"You've got: {appt_list}. Want to change or cancel anything?"
        return pick(
            "You don't have any appointments right now. Want me to book one?",
            "Nothing on file. Shall I set something up?",
        )

    # 2. Gender
    if any(p.search(text_lower) for p in _GENDER_PATTERNS):
        return get_gender_spoken()

    # 3. Location
    if any(w in text_lower for w in _LOCATION_KEYWORDS):
        return f"We're at {SALON_ADDRESS}. Would love to see you!"

    # 4. Hours
    if any(w in text_lower for w in _HOURS_KEYWORDS):
        return f"We're open {SALON_HOURS}, seven days a week."

    # 5. Services
    if any(w in text_lower for w in _SERVICE_KEYWORDS):
        return f"We offer {get_services_spoken()}. Would you like to book?"

    # 6. Prices
    if any(w in text_lower for w in _PRICE_KEYWORDS):
        return get_prices_spoken()

    # 7. Availability
    if any(w in text_lower for w in _AVAIL_KEYWORDS):
        if not normalized.get("date"):
            return "Sure, which date are you looking at?"
        if not session.get("service"):
            return "Which service would you like me to check?"
        slots = get_available_slots(normalized["date"], session["service"])
        if not slots:
            return f"Nothing open on {format_date_spoken(normalized['date'])}. Want to try another day?"
        return f"On {format_date_spoken(normalized['date'])}: {format_slots(slots)}"

    # 8. If LLM classified as query but no keyword matched →
    #    it's likely a booking query (e.g. "what did I book")
    existing = get_user_appointments(phone_number)
    if existing:
        appt_list = ", ".join([fmt_appointment(a) for a in existing])
        return f"You've got: {appt_list}. Want to change or cancel anything?"
    return pick(
        "I can help with bookings, availability, or salon info. What do you need?",
        "What would you like to know? I'm here to help.",
    )


# ─────────────────────────────────────────────────────────
# BOOKING STEP-BY-STEP FLOW (extracted for clarity)
#
# Called when:
#   - intent is booking/confirmation/other with booking context
# Asks for missing fields ONE at a time, validates, books.
# ─────────────────────────────────────────────────────────
async def _run_booking_flow(session, normalized, phone_number, ai_data, intent):
    """Step-by-step booking flow. Returns response string."""

    # ── Validate service exists in DB ──
    if session.get("service"):
        svc = get_service_by_name(session["service"])
        if not svc:
            session["service"] = None
            return f"Hmm, we don't offer that. We have {get_services_spoken()}. Which one?"

    # ── Collect missing fields one at a time ──
    if not session.get("service"):
        return f"Which service? We have {get_services_spoken()}."

    if not session.get("date"):
        return pick(
            f"Got it, {session['service']}. When would you like to come in?",
            f"Sure, when would you like your {session['service']}?",
        )

    if not session.get("time"):
        return pick("What time works for you?", "And what time would you prefer?")

    # ── Validate date/time ──
    if normalized.get("date") and normalized.get("time"):
        is_valid, error = is_valid_datetime(normalized["date"], normalized["time"])
        if not is_valid:
            if "passed" in error or "too soon" in error:
                session["time"] = None
            elif "advance" in error:
                session["date"] = None
            return error

    # ── Check slot availability ──
    if not is_slot_available(normalized["date"], normalized["time"], session["service"]):
        slots = get_available_slots(normalized["date"], session["service"])
        if not slots:
            session["date"] = None
            return f"Sorry, {format_date_spoken(normalized['date'])} is fully booked. Want to try another day?"
        session["time"] = None
        return f"That slot's taken. How about: {format_slots(slots)}?"

    # ── Collect name ──
    if not session.get("name"):
        return pick("Great, that's available! May I have your name?", "Perfect slot! And your name, please?")

    # ── Ask confirmation (skip if this IS a confirmation intent) ──
    if intent != "confirmation" and not ai_data.confirmed:
        return (
            f"Just to confirm — {session['service']} on {format_date_spoken(normalized['date'])} "
            f"at {format_time_spoken(normalized['time'])} for {session['name']}. Shall I book it?"
        )

    # ── CONFIRMED: create appointment ──

    # If we're modifying, cancel the old one NOW (atomically with new creation)
    mod = session.get("modifying_appointment")
    if mod:
        try:
            cancel_specific_appointment(
                phone_number,
                service=mod.get("service"),
                date=mod.get("date"),
                time=mod.get("time")
            )
            asyncio.create_task(send_modification_sms(
                phone_number, mod, "New booking confirmed."
            ))
        except Exception as e:
            print(f"⚠️ Old booking cancel during modify: {e}")
        session["modifying_appointment"] = None

    try:
        appointment = create_appointment({
            **normalized,
            "name": session.get("name"),
            "phone_number": phone_number
        })
    except Exception as e:
        return str(e)

    booked_svc = appointment['service']
    booked_name = appointment['name']
    booked_date = format_date_spoken(appointment['date'])
    booked_time = format_time_spoken(appointment['time'])

    # Capture pending before reset
    pending = list(session.get("pending_services", []))

    reset_session(phone_number)
    asyncio.create_task(send_booking_sms(phone_number, appointment))

    # ── Multi-service: queue next service ──
    if pending:
        next_svc = pending.pop(0)
        new_session = get_session(phone_number)
        new_session["service"] = next_svc
        new_session["name"] = booked_name
        new_session["pending_services"] = pending
        return (
            f"Done! Your {booked_svc} is booked for {booked_date} at {booked_time}. "
            f"Now let's book your {next_svc}. Same date and time, or different?"
        )

    return pick(
        f"You're all set, {booked_name}! {booked_svc.capitalize()} on {booked_date} at {booked_time}. See you!",
        f"Perfect, {booked_name}! Booked your {booked_svc} for {booked_date} at {booked_time}. See you then!",
    )


# ─────────────────────────────────────────────────────────
# MAIN CONVERSATION HANDLER
#
# Pipeline:
#   1. LLM extraction (intent + entities)
#   2. Context resolution ("same time" → actual value)
#   3. Session update (extracted data → session)
#   4. Normalization + validation
#   5. Strict intent routing
# ─────────────────────────────────────────────────────────
async def handle_conversation(user_text: str, phone_number: str):

    session = get_session(phone_number)
    text_lower = user_text.lower()

    add_to_history(phone_number, "user", user_text)

    # ═══════════════════════════════════════════════════════
    # STEP 1: LLM EXTRACTION
    # ═══════════════════════════════════════════════════════
    try:
        ai_data = await generate_ai_response(user_text, session)
        print("🧠 AI DATA:", ai_data)
    except Exception as e:
        print("🔥 LLM FAILED:", repr(e))
        return "Sorry, I didn't catch that. Could you say it again?"

    intent = ai_data.intent or "other"

    # ═══════════════════════════════════════════════════════
    # STEP 2: INTENT CORRECTION
    #
    # "confirmation + new data" → booking update
    # This prevents "yes, make it a facial" from being a pure confirm.
    # ═══════════════════════════════════════════════════════
    if intent == "confirmation":
        has_new_data = any(clean_value(getattr(ai_data, k, None)) for k in ["service", "date", "time"])
        if has_new_data:
            intent = "booking"
            print("🔄 Confirmation had new data → reclassified as booking")

    # ═══════════════════════════════════════════════════════
    # STEP 3: CONTEXT RESOLUTION + SESSION UPDATE
    #
    # Resolve "same time" etc., then merge extracted data into session.
    # Multi-service: split and queue.
    # ═══════════════════════════════════════════════════════
    raw_service = clean_value(getattr(ai_data, "service", None))
    if raw_service:
        first_svc, extras = _parse_multi_service(raw_service)
        if first_svc:
            session["service"] = first_svc
        if extras:
            session["pending_services"] = extras
            print(f"📋 Multi-service: first={first_svc}, pending={extras}")

    # Resolve context references BEFORE storing
    raw_date = clean_value(getattr(ai_data, "date", None))
    raw_time = clean_value(getattr(ai_data, "time", None))
    resolved_date, resolved_time = _resolve_context(session, raw_date, raw_time)

    if resolved_date:
        session["date"] = resolved_date
    if resolved_time:
        session["time"] = resolved_time

    raw_name = clean_value(getattr(ai_data, "name", None))
    if raw_name:
        session["name"] = raw_name

    # Update customer record if name extracted
    if raw_name:
        try:
            from app.services.customer_service import get_or_create_customer
            get_or_create_customer(phone_number, name=raw_name)
        except Exception as e:
            print(f"⚠️ Customer name update error: {e}")

    # ═══════════════════════════════════════════════════════
    # STEP 4: NORMALIZE + VALIDATE
    #
    # Only validate for booking-type intents.
    # Cancellation/query/greeting don't need date/time validation.
    # ═══════════════════════════════════════════════════════
    normalized = normalize_datetime(session)

    # Invalid date (e.g. Feb 30) → clear and tell user
    if session.get("date") and not normalized.get("date"):
        session["date"] = None
        if intent in ("booking", "confirmation", "modification", "other"):
            return "That date doesn't seem right. I can book for today, tomorrow, or the day after."

    if session.get("time") and not normalized.get("time"):
        session["time"] = None
        if intent in ("booking", "confirmation", "modification", "other"):
            return "I couldn't understand that time. Could you say it like '2 PM' or '11 AM'?"

    # Full validation (only for booking-related intents)
    if intent in ("booking", "confirmation", "modification", "other"):
        if normalized.get("date") and normalized.get("time"):
            is_valid, error = is_valid_datetime(normalized["date"], normalized["time"])
            if not is_valid:
                if "passed" in error or "too soon" in error:
                    session["time"] = None
                elif "advance" in error:
                    session["date"] = None
                return error

    # ═══════════════════════════════════════════════════════
    # STEP 5: STRICT INTENT ROUTING
    #
    # Each intent runs its own isolated logic.
    # No fall-through between intent handlers.
    # ═══════════════════════════════════════════════════════

    # ── GREETING ──
    if intent == "greeting":
        # Check if user also asked something ("hi, I want to book a haircut")
        has_booking_words = any(w in text_lower for w in ["book", "want", "need", "schedule"])
        has_query_words = any(w in text_lower for w in [
            "appointment", "booking", "booked", "have any", "existing", "current",
            "service", "price", "cost", "available", "slot",
            "where", "location", "address", "hour", "timing", "gender"
        ])

        greeting = pick("Hi there! ", "Hey! ", "Hello! ")

        if has_query_words:
            query_response = _handle_query(text_lower, normalized, session, phone_number)
            return greeting + query_response

        if has_booking_words and session.get("service"):
            return greeting + f"Sure, when would you like your {session['service']}?"

        if has_booking_words:
            return greeting + f"What service would you like? We have {get_services_spoken()}."

        return pick(
            f"Hi, thanks for calling {SALON_NAME}! How can I help?",
            f"Hello! Welcome to {SALON_NAME}. What can I do for you?",
        )

    # ── GRATITUDE ──
    if intent == "gratitude":
        return pick("Of course! Anything else?", "Happy to help! Need anything else?")

    # ── FAREWELL ──
    if intent == "farewell":
        full_reset_session(phone_number)
        return pick(
            f"Thanks for calling {SALON_NAME}! Have a great day.",
            "Bye! Take care, see you soon.",
        )

    # ── DECLINE ──
    if intent == "decline":
        full_reset_session(phone_number)
        return pick("No worries! Call anytime. Bye!", "Sure thing. Have a great day!")

    # ── QUERY (isolated — DB accessed only here) ──
    if intent == "query":
        return _handle_query(text_lower, normalized, session, phone_number)

    # ── CANCEL ALL ──
    if intent == "cancel_all":
        cancelled = cancel_all_appointments(phone_number)
        reset_session(phone_number)
        if not cancelled:
            return "You don't have any active bookings to cancel."
        for appt in cancelled:
            asyncio.create_task(send_cancellation_sms(phone_number, appt))
        n = len(cancelled)
        if n == 1:
            return f"Done, cancelled your {fmt_appointment(cancelled[0])}. Anything else?"
        return f"All done! Cancelled {n} appointments. Anything else?"

    # ── CANCELLATION (single) ──
    if intent == "cancellation":
        # Catch "cancel all" phrases that LLM might not tag as cancel_all
        if any(w in text_lower for w in ["all", "everything", "every"]):
            cancelled = cancel_all_appointments(phone_number)
            reset_session(phone_number)
            if not cancelled:
                return "You don't have any active bookings to cancel."
            for appt in cancelled:
                asyncio.create_task(send_cancellation_sms(phone_number, appt))
            n = len(cancelled)
            return f"All done! Cancelled {n} appointment{'s' if n > 1 else ''}. Anything else?"

        try:
            appointment = cancel_specific_appointment(
                phone_number,
                service=normalized.get("service"),
                date=normalized.get("date"),
                time=normalized.get("time")
            )
            reset_session(phone_number)
            asyncio.create_task(send_cancellation_sms(phone_number, appointment))
            return pick(
                f"Done, your {fmt_appointment(appointment)} is cancelled. Anything else?",
                f"Cancelled your {fmt_appointment(appointment)}. Need anything else?",
            )
        except Exception:
            existing = get_user_appointments(phone_number)
            if existing:
                appt_list = ", ".join([fmt_appointment(a) for a in existing])
                return f"I see these: {appt_list}. Which one should I cancel?"
            return "You don't have any active bookings to cancel."

    # ── MODIFICATION (safe: don't delete old until confirmed) ──
    if intent == "modification":
        # If there's already an active modification in session, continue booking flow
        if session.get("modifying_appointment"):
            return await _run_booking_flow(session, normalized, phone_number, ai_data, intent)

        # Look up what to modify from DB
        existing = get_user_appointments(phone_number)
        if not existing:
            return "You don't have a booking to modify. Want me to set one up?"

        # Store the appointment being modified (NOT deleted yet)
        target = existing[-1]  # most recent
        session["modifying_appointment"] = {
            "id": target["id"],
            "service": target["service"],
            "date": target["date"],
            "time": target["time"],
        }
        print(f"📝 Modification: storing old appointment in session (NOT deleted)")

        # Pre-fill session with old values, then override with new
        if not session.get("name"):
            session["name"] = target.get("name")
        if not session.get("service"):
            session["service"] = target["service"]
        if not session.get("date"):
            session["date"] = str(target["date"])
        if not session.get("time"):
            session["time"] = str(target["time"])

        # Apply any new values the user specified
        if raw_service:
            session["service"] = raw_service
        if resolved_date and raw_date:  # user explicitly gave new date
            session["date"] = resolved_date
        if resolved_time and raw_time:  # user explicitly gave new time
            session["time"] = resolved_time

        # Re-normalize with updated session
        normalized = normalize_datetime(session)

        # Go through booking flow for the new details
        return await _run_booking_flow(session, normalized, phone_number, ai_data, "booking")

    # ── CONFIRMATION (pure — no new data) ──
    if intent == "confirmation":
        # Fall through to booking flow to finalize
        return await _run_booking_flow(session, normalized, phone_number, ai_data, intent)

    # ── BOOKING ──
    if intent == "booking":
        return await _run_booking_flow(session, normalized, phone_number, ai_data, intent)

    # ── OTHER (with or without booking context) ──
    has_booking_context = any(session.get(k) for k in ["service", "date", "time", "name"])
    if has_booking_context:
        # User is mid-booking, continue the flow
        return await _run_booking_flow(session, normalized, phone_number, ai_data, intent)

    return pick(
        "How can I help? I can book, check availability, or answer questions.",
        "What can I do for you? Booking, availability, or questions — I'm here.",
    )