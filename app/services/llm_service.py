import os
import asyncio
import json
from dotenv import load_dotenv
from groq import AsyncGroq
from app.models.ai_response import AIResponse
from app.services.db_service import get_all_services

load_dotenv()

async_client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))


# ─────────────────────────────────────────────────────────
# DIRECTIVE-BASED PROMPT
#
# The backend computes a DIRECTIVE that tells the LLM
# exactly what to say. The LLM only:
#   1. Phrases the directive naturally (1-2 sentences)
#   2. Extracts any new entities from the user's message
#
# The LLM does NOT decide the conversation flow.
# ─────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a receptionist at Samir's Salon, on a phone call.

CLOCK: {current_date} ({current_day}) {current_time}

CURRENT BOOKING STATE:
{state_memory}

RECENT CONVERSATION:
{history}

YOUR TASK (follow this exactly):
{directive}

SALON INFO (use only if customer asks):
- Services: haircut (200 rupees), facial (500 rupees), hair spa (800 rupees)
- Hours: 10 AM to 9 PM, every day
- Address: 123 MG Road, Near City Mall, Mumbai
ALL THE SERVICES THAT THE SALON PROVIDES: {get_all_services}

RULES:
1. Follow YOUR TASK above. Do not deviate.
2. Keep your response to 1-2 short sentences. Be warm but concise.
3. Extract any NEW information from the user's words into the STATE JSON.
4. If the user asks a question (prices, hours, services), answer it briefly, then continue with YOUR TASK.
5. Use CLOCK to resolve relative dates (tomorrow, today, next Monday, etc.) into YYYY-MM-DD.
6. Only set "confirmed" to true if the user explicitly agrees to book (says yes, sure, confirm, etc.).
7. Do not repeat information the user already provided.

OUTPUT (exactly this format, once):
MESSAGE:
<your spoken response, 1-2 sentences>

STATE:
{{"intent": "booking|cancellation|query|greeting|farewell", "service": "haircut|facial|hair spa|null", "date": "YYYY-MM-DD|null", "time": "HH:MM|null", "name": "string|null", "confirmed": true|false}}"""


# ─────────────────────────────────────────────────────────
# STREAMING LLM CALL
# ─────────────────────────────────────────────────────────
async def generate_ai_response_stream(user_text: str, session: dict, directive: str):
    """Stream LLM response with a backend-provided directive."""
    from app.services.session_service import get_history_text, get_state_memory
    from app.utils.datetime_utils import now_ist

    phone = session.get("phone_number", "")
    history_text = get_history_text(phone)
    state_memory = get_state_memory(phone)

    now = now_ist()

    system_prompt = SYSTEM_PROMPT.format(
        state_memory=json.dumps(state_memory, indent=2),
        history=history_text if history_text else "(new call — greet them)",
        directive=directive,
        current_time=now.strftime("%H:%M"),
        current_date=now.strftime("%Y-%m-%d"),
        current_day=now.strftime("%A"),
    )

    try:
        stream = await asyncio.wait_for(
            async_client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text}
                ],
                temperature=0.3,
                max_tokens=200,
                stream=True,
            ),
            timeout=15.0
        )

        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    except asyncio.TimeoutError:
        print("[ERROR] LLM stream timeout")
        yield "MESSAGE: Sorry, I'm having trouble. Could you say that again?"
    except Exception as e:
        print(f"[ERROR] LLM stream: {e}")
        yield "MESSAGE: Sorry, something went wrong. Could you repeat that?"


# ─────────────────────────────────────────────────────────
# NON-STREAMING LLM CALL (for /voice webhook compat)
# ─────────────────────────────────────────────────────────
async def generate_ai_response(user_text: str, session: dict, directive: str) -> str:
    """Non-streaming LLM call with directive."""
    from app.services.session_service import get_history_text, get_state_memory
    from app.utils.datetime_utils import now_ist

    phone = session.get("phone_number", "")
    history_text = get_history_text(phone)
    state_memory = get_state_memory(phone)

    now = now_ist()

    system_prompt = SYSTEM_PROMPT.format(
        state_memory=json.dumps(state_memory, indent=2),
        history=history_text if history_text else "(new call — greet them)",
        directive=directive,
        current_time=now.strftime("%H:%M"),
        current_date=now.strftime("%Y-%m-%d"),
        current_day=now.strftime("%A"),
    )

    try:
        response = await async_client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text}
            ],
            temperature=0.3,
            max_tokens=200,
        )
        return response.choices[0].message.content or ""
    except Exception as e:
        print(f"[ERROR] LLM: {e}")
        return "MESSAGE: Sorry, something went wrong."


# ─────────────────────────────────────────────────────────
# PARSER
# ─────────────────────────────────────────────────────────
def parse_dual_output(text: str):
    """
    Parses the bipartite LLM response.
    Returns (message_text, state_dict)
    """
    message_part = ""
    state_json = {}

    if not text:
        return "", {}

    try:
        if "STATE:" in text:
            parts = text.split("STATE:", 1)
            message_part = parts[0].replace("MESSAGE:", "").strip()
            state_text = parts[1].strip()
            
            # Extract just the JSON object
            brace_start = state_text.find("{")
            brace_end = state_text.rfind("}") + 1
            
            if brace_start >= 0 and brace_end > brace_start:
                try:
                    state_json = json.loads(state_text[brace_start:brace_end])
                except json.JSONDecodeError:
                    print(f"[WARN] JSON decode failed for state part")
            else:
                print(f"[WARN] No JSON braces found in STATE part")
        elif "MESSAGE:" in text:
            message_part = text.replace("MESSAGE:", "").strip()
        else:
            message_part = text.strip()
            
    except Exception as e:
        print(f"[WARN] parse_dual_output error: {e}")
        message_part = text.strip()

    return message_part, state_json