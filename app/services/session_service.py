# ─────────────────────────────────────────────────────────
# Session Store (in-memory → Redis/DB in production)
#
# Design:
#   - phone_number is the session key (one session per caller)
#   - Booking fields: service, date, time, name
#   - modifying_appointment: holds the DB appointment being modified
#     (NOT deleted until user confirms the new booking)
#   - pending_services: queue for multi-service sequential booking
#   - last_booked_date / last_booked_time: carry forward for multi-service
#   - history: last N conversation turns for LLM context
# ─────────────────────────────────────────────────────────

sessions = {}

MAX_HISTORY = 10


def get_session(session_id: str):
    if session_id not in sessions:
        sessions[session_id] = _empty_session(session_id)
    return sessions[session_id]


def _empty_session(session_id: str):
    return {
        "phone_number": session_id,
        # ── State Memory (Independent Source of Truth) ──
        "service": None,
        "date": None,
        "time": None,
        "name": None,
        "confirmed": False,
        "state": "INIT",
        # ── Transient Flags ──
        "booking_created": False,
        "waiting_for": None,
        "last_error": None,
        # ── Transactional State ──
        "modifying_appointment": None,
        "pending_services": [],
        "last_booked_date": None,
        "last_booked_time": None,
        "pending_cancel_candidates": None,
        # ── Persistent Identity ──
        "db_customer_name": None,
        # ── Context Memory (Sliding Window) ──
        "history": [],
        "last_intent": None,
    }


def get_state_memory(session_id: str) -> dict:
    """Return the structured booking state for LLM context."""
    session = get_session(session_id)
    return {
        "service": session.get("service"),
        "date": session.get("date"),
        "time": session.get("time"),
        "name": session.get("name"),
        "confirmed": session.get("confirmed", False)
    }


def add_to_history(session_id: str, role: str, text: str):
    """Append a turn. Keeps last MAX_HISTORY turns (sliding window)."""
    session = get_session(session_id)
    session["history"].append({"role": role, "text": text})
    if len(session["history"]) > MAX_HISTORY:
        session["history"] = session["history"][-MAX_HISTORY:]


def get_history_text(session_id: str) -> str:
    """Format history for LLM prompt injection."""
    session = get_session(session_id)
    if not session["history"]:
        return ""
    lines = []
    for turn in session["history"]:
        prefix = "Customer" if turn["role"] == "user" else "Agent"
        lines.append(f"{prefix}: {turn['text']}")
    return "\n".join(lines)


def reset_session(session_id: str):
    """Clear booking fields after a booking or cancellation completes.
    Preserves: history, pending_services, db_customer_name, last_booked_*.
    Clears: modifying_appointment (transaction is done)."""
    if session_id in sessions:
        old = sessions[session_id]
        history = old.get("history", [])
        pending = old.get("pending_services", [])
        db_name = old.get("db_customer_name")
        last_date = old.get("last_booked_date")
        last_time = old.get("last_booked_time")

        sessions[session_id] = _empty_session(session_id)
        sessions[session_id]["history"] = history
        sessions[session_id]["pending_services"] = pending
        sessions[session_id]["db_customer_name"] = db_name
        sessions[session_id]["last_booked_date"] = last_date
        sessions[session_id]["last_booked_time"] = last_time
        # Re-populate name from DB record so returning customers skip the name step
        if db_name:
            sessions[session_id]["name"] = db_name


def full_reset_session(session_id: str):
    """Complete wipe: farewell / decline. Only history and db_customer_name survive."""
    if session_id in sessions:
        old = sessions[session_id]
        history = old.get("history", [])
        db_name = old.get("db_customer_name")
        sessions[session_id] = _empty_session(session_id)
        sessions[session_id]["history"] = history
        sessions[session_id]["db_customer_name"] = db_name
        if db_name:
            sessions[session_id]["name"] = db_name