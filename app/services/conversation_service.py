import asyncio
import re
import random
from difflib import get_close_matches
from app.services.session_service import get_session, reset_session, full_reset_session, add_to_history
from app.services.llm_service import generate_ai_response
from app.services.appointment_service import (
    create_appointment,
    cancel_specific_appointment,
    cancel_all_appointments,
    get_user_appointments,
    is_slot_available,
    get_available_slots,
    DuplicateBookingError,
    SlotFullError,
)
from app.services.service_service import get_service_by_name, get_all_services
from app.services.sms_service import send_booking_sms, send_cancellation_sms, send_modification_sms
from app.utils.datetime_utils import normalize_datetime, normalize_date, normalize_time, clean_value
from app.utils.name_utils import is_valid_name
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


async def get_services_spoken():
    services = await asyncio.to_thread(get_all_services)
    if not services:
        return "haircuts, facials, and hair spa treatments"
    names = [s.name for s in services]
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + f", and {names[-1]}"


async def _get_valid_service_names():
    """Returns set of valid service names from DB (lowercase)."""
    services = await asyncio.to_thread(get_all_services)
    return {s.name.lower() for s in services} if services else set()


async def get_prices_spoken():
    services = await asyncio.to_thread(get_all_services)
    if not services:
        return "Please ask our staff for current pricing."
    parts = [f"{s.name} is {s.price} rupees" for s in services]
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + f", and {parts[-1]}"


async def get_gender_spoken():
    services = await asyncio.to_thread(get_all_services)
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
    parts = re.split(r'\s*(?:,\s*|\s+and\s+|\s*\&\s*)\s*', raw_service.strip().lower())
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return None, []
    return parts[0], parts[1:]


# ─────────────────────────────────────────────────────────
# PRE-LLM SERVICE DETECTION (Hybrid NLU Layer)
#
# Fuzzy-matches user text against DB service names BEFORE
# calling the LLM. Returns a "hint", does NOT override intent.
# ─────────────────────────────────────────────────────────
async def _detect_service_hint(text_lower: str) -> str | None:
    """Detect a service name in user text via exact + fuzzy matching.
    Returns the canonical service name or None."""
    valid_services = await _get_valid_service_names()
    if not valid_services:
        return None

    # 1. Exact match
    for svc in valid_services:
        if svc in text_lower:
            return svc

    # 2. Fuzzy match: check each word against service names
    words = text_lower.split()
    for word in words:
        if len(word) < 3:
            continue
        matches = get_close_matches(word, list(valid_services), n=1, cutoff=0.6)
        if matches:
            print(f"🔍 Service hint (fuzzy): '{word}' → '{matches[0]}'")
            return matches[0]

    return None


# ─────────────────────────────────────────────────────────
# SERVICE VALIDATION
#
# Validates an extracted service against the DB whitelist.
# Returns the canonical name or None.
# ─────────────────────────────────────────────────────────
async def _validate_service(raw_service: str) -> str | None:
    """Validate service against DB. Returns canonical name or None."""
    if not raw_service:
        return None

    valid_services = await _get_valid_service_names()
    svc_lower = raw_service.strip().lower()

    # Exact match
    if svc_lower in valid_services:
        return svc_lower

    # Fuzzy match
    matches = get_close_matches(svc_lower, list(valid_services), n=1, cutoff=0.6)
    if matches:
        print(f"🔍 Service validated (fuzzy): '{svc_lower}' → '{matches[0]}'")
        return matches[0]

    print(f"⚠️ Service rejected (not in whitelist): '{raw_service}'")
    return None


# ─────────────────────────────────────────────────────────
# SMART CANCELLATION
# ─────────────────────────────────────────────────────────
def _match_appointments(appointments: list, service=None, date_str=None, time_str=None) -> list:
    """Filter appointments by extracted criteria."""
    matches = list(appointments)

    if service:
        svc_lower = service.lower().strip()
        exact = [a for a in matches if a['service'].lower() == svc_lower]
        if exact:
            matches = exact
        else:
            appt_services = list({a['service'].lower() for a in matches})
            fuzzy = get_close_matches(svc_lower, appt_services, n=1, cutoff=0.5)
            if fuzzy:
                print(f"🔍 Fuzzy service match: '{svc_lower}' → '{fuzzy[0]}'")
                matches = [a for a in matches if a['service'].lower() == fuzzy[0]]

    if date_str:
        parsed_date = normalize_date(date_str)
        if parsed_date:
            matches = [a for a in matches if a['date'] == parsed_date]
        else:
            from app.utils.datetime_utils import today_ist
            if date_str.lower().strip() in {"today"}:
                matches = [a for a in matches if a['date'] == today_ist()]

    if time_str:
        parsed_time = normalize_time(time_str)
        if parsed_time:
            matches = [a for a in matches if a['time'] == parsed_time]

    return matches


async def _cancel_matched(phone_number: str, matched: list) -> tuple[list, list]:
    """Cancel a list of matched appointments. Returns (cancelled, errors)."""
    cancelled = []
    errors = []
    for appt in matched:
        try:
            result = cancel_specific_appointment(
                phone_number,
                service=appt['service'],
                date=appt['date'],
                time=appt['time']
            )
            cancelled.append(result)
        except Exception as e:
            errors.append(str(e))
    return cancelled, errors


async def _handle_smart_cancellation(session, phone_number, ai_data, text_lower):
    """Context-aware cancellation that matches against actual DB appointments."""

    # ── Check for "cancel all" phrases ──
    if any(w in text_lower for w in ["all", "everything", "every"]):
        cancelled = await asyncio.to_thread(cancel_all_appointments, phone_number)
        reset_session(phone_number)
        if not cancelled:
            return "You don't have any active bookings to cancel."
        for appt in cancelled:
            asyncio.create_task(send_cancellation_sms(phone_number, appt))
        n = len(cancelled)
        return f"All done! Cancelled {n} appointment{'s' if n > 1 else ''}. Anything else?"

    existing = await asyncio.to_thread(get_user_appointments, phone_number)
    if not existing:
        session["pending_cancel_candidates"] = None
        return "You don't have any active bookings to cancel."

    raw_service = clean_value(getattr(ai_data, "service", None))
    raw_date = clean_value(getattr(ai_data, "date", None))
    raw_time = clean_value(getattr(ai_data, "time", None))

    # Multi-time: "cancel at 12pm and 2pm"
    time_parts = []
    if raw_time:
        time_parts = re.split(r'\s+and\s+', raw_time.strip())
        if len(time_parts) <= 1:
            time_parts = [raw_time]

    if len(time_parts) > 1:
        all_matched = []
        for tp in time_parts:
            m = _match_appointments(existing, service=raw_service, date_str=raw_date, time_str=tp.strip())
            all_matched.extend(m)
        seen_ids = set()
        matched = []
        for a in all_matched:
            if a['id'] not in seen_ids:
                seen_ids.add(a['id'])
                matched.append(a)
    else:
        matched = _match_appointments(existing, service=raw_service, date_str=raw_date, time_str=raw_time)

    if len(matched) == 1:
        cancelled, _ = await _cancel_matched(phone_number, matched)
        if cancelled:
            session["pending_cancel_candidates"] = None
            reset_session(phone_number)
            asyncio.create_task(send_cancellation_sms(phone_number, cancelled[0]))
            return pick(
                f"Done, your {fmt_appointment(cancelled[0])} is cancelled. Anything else?",
                f"Cancelled your {fmt_appointment(cancelled[0])}. Need anything else?",
            )
        return "Something went wrong cancelling that. Try again?"

    if len(matched) > 1:
        cancelled, _ = await _cancel_matched(phone_number, matched)
        if cancelled:
            session["pending_cancel_candidates"] = None
            reset_session(phone_number)
            for appt in cancelled:
                asyncio.create_task(send_cancellation_sms(phone_number, appt))
            n = len(cancelled)
            if n == 1:
                return f"Done, cancelled your {fmt_appointment(cancelled[0])}. Anything else?"
            return f"Cancelled {n} appointments. Anything else?"

    # 0 matches → ask for clarification
    session["pending_cancel_candidates"] = existing
    appt_list = ", ".join([fmt_appointment(a) for a in existing])
    return f"I see these: {appt_list}. Which one should I cancel?"


async def _resolve_pending_cancellation(session, phone_number, user_text):
    """Resolve a pending cancellation from user's short reply."""
    candidates = session.get("pending_cancel_candidates")
    if not candidates:
        return None

    text_lower = user_text.lower().strip()

    parsed_time = normalize_time(text_lower)
    time_matches = [a for a in candidates if a['time'] == parsed_time] if parsed_time else []

    candidate_services = list({a['service'].lower() for a in candidates})
    service_matches = []

    for svc in candidate_services:
        if svc in text_lower:
            service_matches = [a for a in candidates if a['service'].lower() == svc]
            break

    if not service_matches:
        words = text_lower.split()
        for word in words:
            if len(word) < 3:
                continue
            fuzzy = get_close_matches(word, candidate_services, n=1, cutoff=0.5)
            if fuzzy:
                print(f"🔍 Fuzzy cancel resolve: '{word}' → '{fuzzy[0]}'")
                service_matches = [a for a in candidates if a['service'].lower() == fuzzy[0]]
                break

    if time_matches and service_matches:
        matched = [a for a in time_matches if a in service_matches]
    elif time_matches:
        matched = time_matches
    elif service_matches:
        matched = service_matches
    else:
        parsed_date = normalize_date(text_lower)
        if parsed_date:
            matched = [a for a in candidates if a['date'] == parsed_date]
        else:
            return None

    if len(matched) == 1:
        cancelled, _ = await _cancel_matched(phone_number, matched)
        if cancelled:
            session["pending_cancel_candidates"] = None
            reset_session(phone_number)
            asyncio.create_task(send_cancellation_sms(phone_number, cancelled[0]))
            return pick(
                f"Done, your {fmt_appointment(cancelled[0])} is cancelled. Anything else?",
                f"Cancelled your {fmt_appointment(cancelled[0])}. Need anything else?",
            )
    elif len(matched) > 1:
        cancelled, _ = await _cancel_matched(phone_number, matched)
        if cancelled:
            session["pending_cancel_candidates"] = None
            reset_session(phone_number)
            for appt in cancelled:
                asyncio.create_task(send_cancellation_sms(phone_number, appt))
            n = len(cancelled)
            return f"Cancelled {n} appointments. Anything else?"

    return None


# ─────────────────────────────────────────────────────────
# COMPOUND INTENT DETECTION
# ─────────────────────────────────────────────────────────
_ALSO_PATTERNS = re.compile(
    r'\b(also|and\s+also|plus|along\s+with|as\s+well|too)\b', re.IGNORECASE
)


def _extract_additional_service_from_text(text_lower: str, valid_services: set) -> str | None:
    """If the user's text mentions a new service alongside a confirmation."""
    if not _ALSO_PATTERNS.search(text_lower):
        return None
    for svc_name in valid_services:
        if svc_name in text_lower:
            return svc_name
    return None


# ─────────────────────────────────────────────────────────
# CONTEXT RESOLUTION
# ─────────────────────────────────────────────────────────
_SAME_DATE_PATTERNS = {"same day", "same date", "that day", "that date"}
_SAME_TIME_PATTERNS = {"same time", "that time"}


def _resolve_context(session, raw_date, raw_time):
    """Resolve relative references from session state."""
    resolved_date = raw_date
    resolved_time = raw_time

    if raw_date and raw_date.lower().strip() in _SAME_DATE_PATTERNS:
        if session.get("date"):
            resolved_date = session["date"]
        elif session.get("last_booked_date"):
            resolved_date = str(session["last_booked_date"])
        else:
            resolved_date = None

    if raw_time and raw_time.lower().strip() in _SAME_TIME_PATTERNS:
        if session.get("time"):
            resolved_time = session["time"]
        elif session.get("last_booked_time"):
            resolved_time = str(session["last_booked_time"])
        else:
            resolved_time = None

    return resolved_date, resolved_time


# ─────────────────────────────────────────────────────────
# QUERY HANDLER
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


async def _handle_query(text_lower, normalized, session, phone_number):
    """Route query sub-intents."""

    if _BOOKING_QUERY_PATTERNS.search(text_lower):
        existing = await asyncio.to_thread(get_user_appointments, phone_number)
        if existing:
            seen = set()
            unique = []
            for a in existing:
                key = (a['service'], str(a['date']), str(a['time']))
                if key not in seen:
                    seen.add(key)
                    unique.append(a)
            appt_list = ", ".join([fmt_appointment(a) for a in unique])
            return f"You've got: {appt_list}. Want to change or cancel anything?"
        return pick(
            "You don't have any appointments right now. Want me to book one?",
            "Nothing on file. Shall I set something up?",
        )

    if any(p.search(text_lower) for p in _GENDER_PATTERNS):
        return await get_gender_spoken()

    if any(w in text_lower for w in _LOCATION_KEYWORDS):
        return f"We're at {SALON_ADDRESS}. Would love to see you!"

    if any(w in text_lower for w in _HOURS_KEYWORDS):
        return f"We're open {SALON_HOURS}, seven days a week."

    if any(w in text_lower for w in _SERVICE_KEYWORDS):
        return f"We offer {await get_services_spoken()}. Would you like to book?"

    if any(w in text_lower for w in _PRICE_KEYWORDS):
        return await get_prices_spoken()

    if any(w in text_lower for w in _AVAIL_KEYWORDS):
        if not normalized.get("date"):
            return "Sure, which date are you looking at?"
        if not session.get("service"):
            return "Which service would you like me to check?"
        slots = await asyncio.to_thread(get_available_slots, normalized["date"], session["service"])
        if not slots:
            return f"Nothing open on {format_date_spoken(normalized['date'])}. Want to try another day?"
        return f"On {format_date_spoken(normalized['date'])}: {format_slots(slots)}"

    # Fallback: probably a booking query
    existing = await asyncio.to_thread(get_user_appointments, phone_number)
    if existing:
        seen = set()
        unique = []
        for a in existing:
            key = (a['service'], str(a['date']), str(a['time']))
            if key not in seen:
                seen.add(key)
                unique.append(a)
        appt_list = ", ".join([fmt_appointment(a) for a in unique])
        return f"You've got: {appt_list}. Want to change or cancel anything?"
    return pick(
        "I can help with bookings, availability, or salon info. What do you need?",
        "What would you like to know? I'm here to help.",
    )


# ─────────────────────────────────────────────────────────
# PROMPT VARIATION (prevents asking the same thing twice)
# ─────────────────────────────────────────────────────────
_SERVICE_PROMPTS = [
    "Which service would you like? We have {services}.",
    "What would you like done today? We offer {services}.",
    "Sure! What service are you looking for? We have {services}.",
]

_DATE_PROMPTS = [
    "Got it, {service}. When would you like to come in?",
    "Sure, when would you like your {service}?",
    "{service}, great choice! What date works for you?",
]

_TIME_PROMPTS = [
    "What time works for you?",
    "And what time would you prefer?",
    "What time should I book for?",
]

_NAME_PROMPTS = [
    "Great, that's available! May I have your name?",
    "Perfect slot! And your name, please?",
    "That works! What name should I put the booking under?",
]


def _varied_prompt(prompts: list, session: dict, prompt_key: str, **kwargs) -> str:
    """Pick a prompt that differs from the last one used for this prompt_key."""
    last_used = session.get("_last_prompts", {}).get(prompt_key)
    available = [p for p in prompts if p != last_used] or prompts
    chosen = random.choice(available)

    # Track what we used
    if "_last_prompts" not in session:
        session["_last_prompts"] = {}
    session["_last_prompts"][prompt_key] = chosen

    return chosen.format(**kwargs) if kwargs else chosen


# ─────────────────────────────────────────────────────────
# BOOKING STEP-BY-STEP FLOW
# ─────────────────────────────────────────────────────────
async def _run_booking_flow(session, normalized, phone_number, ai_data, intent, user_text=""):
    """Step-by-step booking flow. Returns response string."""

    # ── Validate service exists in DB ──
    if session.get("service"):
        validated = await _validate_service(session["service"])
        if not validated:
            session["service"] = None
            return f"Hmm, we don't offer that. We have {await get_services_spoken()}. Which one?"
        session["service"] = validated  # canonical name

    # ── Collect missing fields one at a time ──
    if not session.get("service"):
        session["waiting_for"] = "service"
        services = await get_services_spoken()
        return _varied_prompt(_SERVICE_PROMPTS, session, "service", services=services)

    if not session.get("date"):
        session["waiting_for"] = "date"
        return _varied_prompt(_DATE_PROMPTS, session, "date", service=session['service'])

    if not session.get("time"):
        session["waiting_for"] = "time"
        return _varied_prompt(_TIME_PROMPTS, session, "time")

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
    if not await asyncio.to_thread(is_slot_available, normalized["date"], normalized["time"], session["service"]):
        slots = await asyncio.to_thread(get_available_slots, normalized["date"], session["service"])
        if not slots:
            session["date"] = None
            return f"Sorry, {format_date_spoken(normalized['date'])} is fully booked. Want to try another day?"
        session["time"] = None
        return f"That slot's taken. How about: {format_slots(slots)}?"

    # ── Collect name (skip if already known) ──
    if not session.get("name"):
        session["waiting_for"] = "name"
        return _varied_prompt(_NAME_PROMPTS, session, "name")

    # ── Validate name ──
    if not is_valid_name(session["name"]):
        invalid_name = session["name"]
        session["name"] = None
        session["waiting_for"] = "name"
        print(f"⚠️ Invalid name rejected: '{invalid_name}'")
        return "Sorry, I didn't catch your name properly. Could you say just your first name?"
    # ── EARLY DUPLICATE CHECK (UX FIX) ──
    existing = await asyncio.to_thread(get_user_appointments, phone_number)

    for appt in existing:
        if (
            appt["date"] == normalized["date"] and
            appt["time"] == normalized["time"]
        ):
            return (
                f"You already have a {appt['service']} booked at "
                f"{format_time_spoken(appt['time'])} on {format_date_spoken(appt['date'])}. "
                "Would you like to choose a different time?"
            )

    # ── Ask confirmation (skip if this IS a confirmation intent) ──
    if intent != "confirmation" and not ai_data.confirmed:
        session["waiting_for"] = "confirmation"
        return (
            f"Just to confirm — {session['service']} on {format_date_spoken(normalized['date'])} "
            f"at {format_time_spoken(normalized['time'])} for {session['name']}. Shall I book it?"
        )

    # ── CONFIRMED: create appointment ──

    # If modifying, cancel old one NOW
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
        appointment = await asyncio.to_thread(create_appointment, {
            **normalized,
            "name": session.get("name"),
            "phone_number": phone_number
        })
    except DuplicateBookingError:
        session["time"] = None
        return "It looks like you already have a booking at that time. Would you like to choose a different time?"
    except SlotFullError:
        session["time"] = None
        slots = await asyncio.to_thread(get_available_slots, normalized["date"], session["service"])
        if slots:
            return f"That slot just got taken. How about: {format_slots(slots)}?"
        session["date"] = None
        return "Sorry, that day's fully booked now. Want to try another day?"
    except Exception as e:
        print(f"❌ Booking error: {e}")
        return "Something went wrong with the booking. Could you try again?"

    booked_svc = appointment['service']
    booked_name = appointment['name']
    booked_date = appointment['date']
    booked_time = appointment['time']
    booked_date_spoken = format_date_spoken(booked_date)
    booked_time_spoken = format_time_spoken(booked_time)

    # ── Save last booked date/time for multi-service ──
    session["last_booked_date"] = booked_date
    session["last_booked_time"] = booked_time

    # ── Compound intent: check for additional service ──
    valid_services = await _get_valid_service_names()
    additional_svc = _extract_additional_service_from_text(
        user_text.lower(), valid_services - {booked_svc.lower()}
    ) if user_text else None

    pending = list(session.get("pending_services", []))
    if additional_svc and additional_svc not in pending:
        pending.insert(0, additional_svc)
        print(f"📋 Compound intent: enqueued '{additional_svc}'")

    reset_session(phone_number)
    asyncio.create_task(send_booking_sms(phone_number, appointment))

    # ── Multi-service: queue next ──
    if pending:
        next_svc = pending.pop(0)
        new_session = get_session(phone_number)
        new_session["service"] = next_svc
        new_session["pending_services"] = pending
        return (
            f"Done! Your {booked_svc} is booked for {booked_date_spoken} at {booked_time_spoken}. "
            f"Now let's book your {next_svc}. Same date and time, or different?"
        )

    return pick(
        f"You're all set, {booked_name}! {booked_svc.capitalize()} on {booked_date_spoken} at {booked_time_spoken}. See you!",
        f"Perfect, {booked_name}! Booked your {booked_svc} for {booked_date_spoken} at {booked_time_spoken}. See you then!",
    )


# ─────────────────────────────────────────────────────────
# MAIN CONVERSATION HANDLER
#
# Pipeline:
#   1. Pending cancellation resolution
#   2. Pre-LLM service detection (hint)
#   3. LLM extraction (intent + entities)
#   4. Post-LLM intent correction
#   5. Service validation + session update
#   6. Context resolution + normalization
#   7. Strict intent routing
# ─────────────────────────────────────────────────────────
async def handle_conversation(user_text: str, phone_number: str):

    session = get_session(phone_number)
    text_lower = user_text.lower()

    add_to_history(phone_number, "user", user_text)

    # ═══════════════════════════════════════════════════════
    # STEP 0: PENDING CANCELLATION RESOLUTION
    # ═══════════════════════════════════════════════════════
    if session.get("pending_cancel_candidates"):
        result = await _resolve_pending_cancellation(session, phone_number, user_text)
        if result:
            return result
        session["pending_cancel_candidates"] = None

    # ═══════════════════════════════════════════════════════
    # STEP 0.5: PRE-LLM SERVICE DETECTION (hint only)
    # ═══════════════════════════════════════════════════════
    service_hint = await _detect_service_hint(text_lower)
    if service_hint:
        print(f"🔎 Pre-LLM service hint: '{service_hint}'")

    # ═══════════════════════════════════════════════════════
    # STEP 1: LLM EXTRACTION
    # ═══════════════════════════════════════════════════════
    try:
        ai_data = await generate_ai_response(user_text, session)
        print("🧠 AI DATA:", ai_data)
    except Exception as e:
        print("🔥 LLM FAILED:", repr(e))
        return "Sorry, I didn't catch that. Could you say it again?"

    session["waiting_for"] = None

    intent = ai_data.intent or "other"
    session["last_intent"] = intent

    # ═══════════════════════════════════════════════════════
    # STEP 2: POST-LLM INTENT CORRECTION
    #
    # Fix misclassifications:
    # - "haircut" classified as "other" → should be "booking"
    # - Confirmation with new data → booking update
    # - Active booking context + "other" → continue booking
    # ═══════════════════════════════════════════════════════

    # 2a. Service detected but intent is "other" → force booking
    raw_service = clean_value(getattr(ai_data, "service", None))
    detected_service = raw_service or service_hint
    if intent == "other" and detected_service:
        has_booking_context = any(session.get(k) for k in ["service", "date", "time"])
        if has_booking_context or detected_service:
            intent = "booking"
            print(f"🔄 Intent corrected: 'other' → 'booking' (service detected: {detected_service})")
            # Use the hint if LLM didn't extract a service
            if not raw_service and service_hint:
                raw_service = service_hint

    # 2b. Confirmation with genuinely new data → booking update
    if intent == "confirmation":
        has_genuinely_new_data = False
        for field in ["service", "date", "time"]:
            extracted_val = clean_value(getattr(ai_data, field, None))
            if extracted_val:
                session_val = clean_value(session.get(field))
                if not session_val:
                    has_genuinely_new_data = True
                    break
                if field == "date":
                    norm_extracted = normalize_date(extracted_val)
                    norm_session = normalize_date(session_val)
                    if norm_extracted and norm_session and norm_extracted != norm_session:
                        has_genuinely_new_data = True
                        break
                elif field == "time":
                    norm_extracted = normalize_time(extracted_val)
                    norm_session = normalize_time(session_val)
                    if norm_extracted and norm_session and norm_extracted != norm_session:
                        has_genuinely_new_data = True
                        break
                else:
                    if extracted_val.lower().strip() != session_val.lower().strip():
                        has_genuinely_new_data = True
                        break
        if has_genuinely_new_data:
            intent = "booking"
            print("🔄 Confirmation had genuinely new data → reclassified as booking")

    # ═══════════════════════════════════════════════════════
    # STEP 3: CONTEXT RESOLUTION + SAFE SESSION UPDATE
    #
    # Rules:
    # - Never overwrite valid session data with None
    # - Validate services before storing
    # - Cancellation intents don't touch session booking fields
    # ═══════════════════════════════════════════════════════
    raw_date = clean_value(getattr(ai_data, "date", None))
    raw_time = clean_value(getattr(ai_data, "time", None))
    raw_name = clean_value(getattr(ai_data, "name", None))

    if intent not in ("cancellation", "cancel_all"):
        # ── Service: validate before storing ──
        if raw_service:
            first_svc, extras = _parse_multi_service(raw_service)
            if first_svc:
                validated = await _validate_service(first_svc)
                if validated:
                    session["service"] = validated
                else:
                    print(f"⚠️ Extracted service '{first_svc}' not valid, checking hint")
                    if service_hint:
                        session["service"] = service_hint
            if extras:
                # Validate each extra service
                valid_extras = []
                for ex in extras:
                    v = await _validate_service(ex)
                    if v:
                        valid_extras.append(v)
                if valid_extras:
                    session["pending_services"] = valid_extras
                    print(f"📋 Multi-service: first={session.get('service')}, pending={valid_extras}")
        elif service_hint and not session.get("service"):
            # LLM didn't extract but we detected one — store it
            session["service"] = service_hint

        # ── Date/Time: resolve context, then SAFE merge (never overwrite with None) ──
        resolved_date, resolved_time = _resolve_context(session, raw_date, raw_time)

        if resolved_date:
            session["date"] = resolved_date
        if resolved_time:
            session["time"] = resolved_time
    else:
        resolved_date, resolved_time = _resolve_context(session, raw_date, raw_time)

    # ── Name: validate before storing ──
    if raw_name:
        if is_valid_name(raw_name):
            session["name"] = raw_name
        else:
            print(f"⚠️ Invalid name from LLM rejected: '{raw_name}'")

    # Update customer record if valid name
    if raw_name and is_valid_name(raw_name):
        try:
            from app.services.customer_service import get_or_create_customer
            get_or_create_customer(phone_number, name=raw_name)
        except Exception as e:
            print(f"⚠️ Customer name update error: {e}")

    # ═══════════════════════════════════════════════════════
    # STEP 4: NORMALIZE + VALIDATE
    # ═══════════════════════════════════════════════════════
    normalized = normalize_datetime(session)

    if session.get("date") and not normalized.get("date"):
        session["date"] = None
        if intent in ("booking", "confirmation", "modification", "other"):
            return "That date doesn't seem right. I can book for today, tomorrow, or the day after."

    if session.get("time") and not normalized.get("time"):
        session["time"] = None
        if intent in ("booking", "confirmation", "modification", "other"):
            return "I couldn't understand that time. Could you say it like '2 PM' or '11 AM'?"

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
    # ═══════════════════════════════════════════════════════

    # ── GREETING ──
    if intent == "greeting":
        has_booking_words = any(w in text_lower for w in ["book", "want", "need", "schedule"])
        has_query_words = any(w in text_lower for w in [
            "appointment", "booking", "booked", "have any", "existing", "current",
            "service", "price", "cost", "available", "slot",
            "where", "location", "address", "hour", "timing", "gender"
        ])

        customer_name = session.get("name")
        if customer_name:
            greeting = pick(
                f"Welcome back, {customer_name}! ",
                f"Hey {customer_name}, great to hear from you! ",
                f"Hi {customer_name}! ",
            )
        else:
            greeting = pick("Hi there! ", "Hey! ", "Hello! ")

        if has_query_words:
            query_response = await _handle_query(text_lower, normalized, session, phone_number)
            return greeting + query_response

        if has_booking_words and session.get("service"):
            session["waiting_for"] = "date"
            return greeting + f"Sure, when would you like your {session['service']}?"

        if has_booking_words:
            session["waiting_for"] = "service"
            return greeting + f"What service would you like? We have {await get_services_spoken()}."

        if customer_name:
            return pick(
                f"Welcome back, {customer_name}! How can I help you today?",
                f"Hey {customer_name}! What can I do for you?",
            )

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

    # ── QUERY ──
    if intent == "query":
        return await _handle_query(text_lower, normalized, session, phone_number)

    # ── CANCEL ALL ──
    if intent == "cancel_all":
        cancelled = await asyncio.to_thread(cancel_all_appointments, phone_number)
        reset_session(phone_number)
        if not cancelled:
            return "You don't have any active bookings to cancel."
        for appt in cancelled:
            asyncio.create_task(send_cancellation_sms(phone_number, appt))
        n = len(cancelled)
        if n == 1:
            return f"Done, cancelled your {fmt_appointment(cancelled[0])}. Anything else?"
        return f"All done! Cancelled {n} appointments. Anything else?"

    # ── CANCELLATION ──
    if intent == "cancellation":
        return await _handle_smart_cancellation(session, phone_number, ai_data, text_lower)

    # ── MODIFICATION ──
    if intent == "modification":
        if session.get("modifying_appointment"):
            return await _run_booking_flow(session, normalized, phone_number, ai_data, intent, user_text)

        existing = await asyncio.to_thread(get_user_appointments, phone_number)
        if not existing:
            return "You don't have a booking to modify. Want me to set one up?"

        target = existing[-1]
        session["modifying_appointment"] = {
            "id": target["id"],
            "service": target["service"],
            "date": target["date"],
            "time": target["time"],
        }
        print(f"📝 Modification: storing old appointment in session")

        if not session.get("name"):
            session["name"] = target.get("name")
        if not session.get("service"):
            session["service"] = target["service"]
        if not session.get("date"):
            session["date"] = str(target["date"])
        if not session.get("time"):
            session["time"] = str(target["time"])

        if raw_service:
            validated = await _validate_service(raw_service)
            if validated:
                session["service"] = validated
        if resolved_date and raw_date:
            session["date"] = resolved_date
        if resolved_time and raw_time:
            session["time"] = resolved_time

        normalized = normalize_datetime(session)
        return await _run_booking_flow(session, normalized, phone_number, ai_data, "booking", user_text)

    # ── CONFIRMATION ──
    if intent == "confirmation":
        return await _run_booking_flow(session, normalized, phone_number, ai_data, intent, user_text)

    # ── BOOKING ──
    if intent == "booking":
        return await _run_booking_flow(session, normalized, phone_number, ai_data, intent, user_text)

    # ── OTHER (with or without booking context) ──
    has_booking_context = any(session.get(k) for k in ["service", "date", "time"])
    if has_booking_context and not session.get("pending_cancel_candidates"):
        return await _run_booking_flow(session, normalized, phone_number, ai_data, intent, user_text)

    # ── Truly ambiguous: guided clarification ──
    return pick(
        "How can I help? I can book, check availability, or answer questions.",
        "What can I do for you? Booking, availability, or questions — I'm here.",
    )