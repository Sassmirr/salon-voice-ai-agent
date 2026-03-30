# ─────────────────────────────────────────────────────────
# Session Store (in-memory → Redis/DB in production)
#
# Design:
#   - phone_number is the session key (one session per caller)
#   - Booking fields: service, date, time, name
#   - modifying_appointment: holds the DB appointment being modified
#     (NOT deleted until user confirms the new booking)
#   - pending_services: queue for multi-service sequential booking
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
        # ── Modification: holds DB appointment being changed ──
        # Set when user says "modify" → cleared on confirm or abandon
        "modifying_appointment": None,  # dict: {id, service, date, time}
        # ── Multi-service queue ──
        "pending_services": [],
        # ── Conversation history ──
        "history": [],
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
    Preserves: history, pending_services (for multi-service flows).
    Clears: modifying_appointment (transaction is done)."""
    if session_id in sessions:
        history = sessions[session_id].get("history", [])
        pending = sessions[session_id].get("pending_services", [])
        sessions[session_id] = _empty_session(session_id)
        sessions[session_id]["history"] = history
        sessions[session_id]["pending_services"] = pending


def full_reset_session(session_id: str):
    """Complete wipe: farewell / decline. Only history survives."""
    if session_id in sessions:
        history = sessions[session_id].get("history", [])
        sessions[session_id] = _empty_session(session_id)
        sessions[session_id]["history"] = history