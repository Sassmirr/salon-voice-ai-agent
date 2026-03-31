import os
import asyncio
from dotenv import load_dotenv
from groq import Groq
from app.models.ai_response import AIResponse

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))


# ─────────────────────────────────────────────────────────
# EXTRACTION PROMPT
#
# Single responsibility: extract intent + entities from speech.
# Context resolution rules tell the LLM to RESOLVE references
# like "same time" into actual values using conversation history.
# ─────────────────────────────────────────────────────────
EXTRACTION_PROMPT = """You are extracting structured data from a salon caller's message.

Extract the intent AND booking details.

INTENT must be one of:
- booking (user wants to book/schedule, INCLUDING "also book another", "add a service", "I want X and Y")
- cancellation (user wants to cancel ONE specific appointment)
- cancel_all (user wants to cancel ALL appointments — "cancel everything", "cancel all")
- modification (user wants to CHANGE an existing appointment — "change to", "switch to", "move to")
- confirmation (user says yes/okay/sure/confirm/go ahead — with NO new booking details)
- decline (user says no/nothing/not now/no thanks/never mind/that's all)
- greeting (user says hi/hello/hey — ONLY when there is no active booking context)
- gratitude (user says thank you/thanks)
- farewell (user says bye/goodbye/see you/talk later)
- query (user asks about services/prices/hours/location/gender OR asks about their existing appointments/bookings)
- other (anything else)

CONTEXT AWARENESS (CRITICAL — READ THIS FIRST):
- You are given a "waiting_for" field that tells you what the agent just asked for
- If waiting_for=name → the user's message is MOST LIKELY their name. Extract it as name=<their message>, intent=other
- If waiting_for=date → try to interpret the message as a date. intent=booking
- If waiting_for=time → try to interpret the message as a time. intent=booking
- If waiting_for=service → try to interpret the message as a service name. intent=booking
- If waiting_for=confirmation → "yes"/"sure"/"okay" → intent=confirmation, confirmed=true
- The waiting_for hint is STRONG but not absolute. If the user clearly changes topic (e.g. "cancel my appointment" while waiting_for=name), follow the user's actual intent.
- When there is an active booking in progress (service/date/time set), do NOT classify ambiguous inputs as "greeting"

CONTEXT RESOLUTION:
- You are given conversation history and current booking state
- If user says "same time" → extract the ACTUAL time from history/state (e.g. "4pm"), NOT the literal "same time"
- If user says "same day" / "same date" → extract the ACTUAL date from history/state, NOT the literal
- If user says "at that time" / "then" → resolve from context
- If user says "along with it" / "also" / "add" → this is BOOKING intent (adding), NOT modification
- If you cannot resolve a reference, use "none"

MULTI-SERVICE:
- If user mentions multiple services ("haircut and facial"), extract ONLY the first one
- The system handles the rest via a pending queue

CRITICAL RULES:
- ONLY extract what the user EXPLICITLY says in their NEW message
- DO NOT repeat or echo back values from the booking state or conversation history
- If a field is already in the booking state and the user did NOT mention it again, output "none" for that field
- Use "none" (lowercase) if not mentioned and not resolvable
- Keep relative dates exactly as spoken: "today" → "today", "tomorrow" → "tomorrow". Do NOT convert to absolute dates like "March 31st"
- For confirmation: when user just says "yes"/"sure"/"okay"/"go ahead" → intent=confirmation, confirmed=true, ALL other fields = none
- "cancel all" / "cancel everything" → cancel_all (NOT cancellation)

Return EXACTLY this format, one field per line, nothing else:

intent=other
service=none
date=none
time=none
name=none
confirmed=false

Examples:

User: "I want a haircut tomorrow at 3pm"
intent=booking
service=haircut
date=tomorrow
time=3pm
name=none
confirmed=false

User: "yes please book it"
intent=confirmation
service=none
date=none
time=none
name=none
confirmed=true

User: "my name is Sameer"
intent=other
service=none
date=none
time=none
name=Sameer
confirmed=false

User: "cancel my haircut appointment"
intent=cancellation
service=haircut
date=none
time=none
name=none
confirmed=false

User: "cancel all my appointments"
intent=cancel_all
service=none
date=none
time=none
name=none
confirmed=false

User: "can you also book a facial along with it"
intent=booking
service=facial
date=none
time=none
name=none
confirmed=false

User: "change my appointment to a facial"
intent=modification
service=facial
date=none
time=none
name=none
confirmed=false

User: "what did I book" or "do I have any bookings" or "is my appointment set"
intent=query
service=none
date=none
time=none
name=none
confirmed=false

User: "what services do you offer" or "how much is a facial"
intent=query
service=none
date=none
time=none
name=none
confirmed=false

User: "at the same time" (when booking state has time=4pm)
intent=booking
service=none
date=none
time=4pm
name=none
confirmed=false

User: "no" or "no thanks"
intent=decline
service=none
date=none
time=none
name=none
confirmed=false

User: "bye"
intent=farewell
service=none
date=none
time=none
name=none
confirmed=false

User: "yes" (when booking state has service=haircut, date=today, time=2pm, name=Samir)
intent=confirmation
service=none
date=none
time=none
name=none
confirmed=true

User: "sure go ahead" (when booking state has service=facial, date=tomorrow, time=3pm)
intent=confirmation
service=none
date=none
time=none
name=none
confirmed=true

User: "samir" (when waiting_for=name)
intent=other
service=none
date=none
time=none
name=samir
confirmed=false

User: "today" (when waiting_for=date)
intent=booking
service=none
date=today
time=none
name=none
confirmed=false

User: "2 pm" (when waiting_for=time)
intent=booking
service=none
date=none
time=2pm
name=none
confirmed=false

Now extract from the user's message:"""


# ─────────────────────────────────────────────────────────
# TEXT EXTRACTION
# ─────────────────────────────────────────────────────────
def get_text(response):
    if response.choices and response.choices[0].message.content:
        return response.choices[0].message.content.strip()
    return ""


# ─────────────────────────────────────────────────────────
# LLM CALL (Groq — extraction with context)
# ─────────────────────────────────────────────────────────
def call_llm_extract(user_text: str, history_text: str = "", session_context: str = ""):

    user_message = ""
    if history_text:
        user_message += f"Conversation so far:\n{history_text}\n\n"
    if session_context:
        user_message += f"Current booking state: {session_context}\n\n"
    user_message += f"Now extract from this new message: {user_text}"

    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": EXTRACTION_PROMPT},
            {"role": "user", "content": user_message}
        ],
        temperature=0,
        max_tokens=150,
    )

    return get_text(response)


# ─────────────────────────────────────────────────────────
# PARSE EXTRACTION OUTPUT (line-based, not JSON)
# ─────────────────────────────────────────────────────────
def parse_extraction(text: str):
    data = {
        "intent": "other",
        "service": None,
        "date": None,
        "time": None,
        "name": None,
        "confirmed": False
    }

    try:
        for line in text.split("\n"):
            if "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip().lower()
            value = value.strip().strip("<>\"'").strip()

            if key not in data:
                continue

            if value.lower() in ("none", "n/a", ""):
                value = None

            if key == "confirmed":
                data[key] = value is not None and value.lower() in ("true", "yes")
            elif key == "intent":
                data[key] = value if value else "other"
            else:
                data[key] = value

    except Exception as e:
        print("⚠️ Extraction parse error:", e)

    return data


# ─────────────────────────────────────────────────────────
# MAIN: generate_ai_response
# ─────────────────────────────────────────────────────────
async def generate_ai_response(user_text, session):
    try:
        from app.services.session_service import get_history_text
        phone = session.get("phone_number", "")
        history_text = get_history_text(phone)

        # Build current session state for context resolution
        state_parts = []
        if session.get("waiting_for"):
            state_parts.append(f"waiting_for={session['waiting_for']}")
        if session.get("service"):
            state_parts.append(f"service={session['service']}")
        if session.get("date"):
            state_parts.append(f"date={session['date']}")
        if session.get("time"):
            state_parts.append(f"time={session['time']}")
        if session.get("name"):
            state_parts.append(f"name={session['name']}")

        # Include modification context if active
        mod = session.get("modifying_appointment")
        if mod:
            state_parts.append(f"modifying_appointment=(service={mod.get('service')}, date={mod.get('date')}, time={mod.get('time')})")

        pending = session.get("pending_services", [])
        if pending:
            state_parts.append(f"pending_services={pending}")

        session_context = ", ".join(state_parts) if state_parts else ""

        extraction_text = await asyncio.to_thread(
            call_llm_extract, user_text, history_text, session_context
        )

        print("🔍 EXTRACTION RAW:", extraction_text)

        extracted = parse_extraction(extraction_text)

        return AIResponse(
            message=None,
            intent=extracted["intent"],
            service=extracted["service"],
            date=extracted["date"],
            time=extracted["time"],
            name=extracted["name"],
            confirmed=extracted["confirmed"]
        )

    except Exception as e:
        print("❌ LLM ERROR:", e)
        return AIResponse(
            message="Sorry, I'm having trouble right now.",
            intent="other",
            service=None, date=None, time=None, name=None, confirmed=False
        )