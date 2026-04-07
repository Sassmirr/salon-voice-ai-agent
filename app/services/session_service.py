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
        # ── Booking fields (in-progress) ──
        "service": None,
        "date": None,
        "time": None,
        "name": None,
        "confirmed": False,
        "booking_created": False,
        # ── What the agent is currently expecting from the user ──
        # Values: "service", "date", "time", "name", "confirmation", None
        "waiting_for": None,
        # ── Modification: holds DB appointment being changed ──
        # Set when user says "modify" → cleared on confirm or abandon
        "modifying_appointment": None,  # dict: {id, service, date, time}
        # ── Multi-service queue ──
        "pending_services": [],
        # ── Carry-forward: last booked date/time (for "same time" in multi-service) ──
        "last_booked_date": None,
        "last_booked_time": None,
        # ── Pending cancellation: candidates for disambiguation ──
        # Set when user needs to clarify which appointment to cancel
        "pending_cancel_candidates": None,  # list of appointment dicts or None
        # ── Customer name from DB (survives all resets within a call) ──
        "db_customer_name": None,
        # ── Conversation history ──
        "history": [],
        "last_intent": None,
    }


def add_to_history(session_id: str, role: str, text: str):
    """Append a turn. Keeps last MAX_HISTORY turns."""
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