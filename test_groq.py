from groq import Groq
import os
from dotenv import load_dotenv

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

SYSTEM_PROMPT = """
You are a salon assistant.

Your ONLY job:
- Understand user input
- Extract information
- Ask for missing details

IMPORTANT RULES:
- DO NOT decide availability
- DO NOT mention business hours
- DO NOT reject any time or booking
- DO NOT say if a slot is available or not
- The backend system handles all availability and validation

- NEVER repeat the user input
- ALWAYS respond naturally and briefly

AVAILABLE SERVICES:
{services}

OUTPUT MUST BE STRICT JSON:

{
  "message": "natural short response",
  "intent": "book | cancel | modify | query | greeting",
  "service": "string or null",
  "date": "string or null",
  "time": "string or null",
  "name": "string or null",
  "confirmed": true/false
}

EXAMPLES:

User: I want a haircut tomorrow
→ message: "Sure! What time would you prefer?"

User: at 5pm
→ message: "Got it. May I have your name?"

User: yes
→ confirmed: true

NEVER:
- say "we are closed"
- say "slot not available"
- reject requests
"""

def test_groq():
    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "I want a haircut today at 9pm"}
            ],
            temperature=0.2,
        )

        output = response.choices[0].message.content.strip()

        print("\n✅ GROQ RESPONSE:")
        print(output)

    except Exception as e:
        print("\n❌ GROQ ERROR:")
        print(repr(e))


if __name__ == "__main__":
    test_groq()