import os
import json
import time
from google import genai
from dotenv import load_dotenv

load_dotenv()


class AIService:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            print("Warning: GEMINI_API_KEY not found in environment")

        self.client = genai.Client(api_key=api_key) if api_key else None
        self.model = "gemini-3.1-flash-lite-preview"

        # In-memory cache
        self._cache = {}
        self._cache_ttl = 300  # 5 minutes

    # -----------------------------
    # Cache Helpers
    # -----------------------------
    def _get_cache_key(self, data: dict, mode: str) -> str:
        data_str = json.dumps(data, sort_keys=True)
        return f"{mode}:{hash(data_str)}"

    def _get_cached(self, key):
        now = time.time()
        if key in self._cache:
            timestamp, value = self._cache[key]
            if now - timestamp < self._cache_ttl:
                print(f"⚡ Using cached AI insights ({key})")
                return value
        return None

    def _set_cache(self, key, value):
        self._cache[key] = (time.time(), value)

    # -----------------------------
    # Core Method
    # -----------------------------
    def get_ai_insights(self, data: dict, mode: str = "full", force: bool = False) -> list:
        if not self.client:
            return ["AI Insights unavailable (missing API key)."]

        cache_key = self._get_cache_key(data, mode)

        # Skip cache if force=True
        if not force:
            cached = self._get_cached(cache_key)
            if cached:
                return cached

        # -----------------------------
        # Format Services
        # -----------------------------
        services_list = data.get("services", [])
        services_str = "\n".join(
            f"- {s['name']}: {s['count']} bookings"
            for s in services_list
        ) if services_list else "No service data available"

        available_services = data.get("available_services", [])

        # -----------------------------
        # Mode Logic
        # -----------------------------
        if mode == "short":
            task_desc = """
Generate EXACTLY 2 ultra-concise business highlights for a dashboard.

STRICT RULES:
- Each insight must be UNDER 10 words.
- Use ONLY one short sentence
- NO commas, NO explanations, NO clauses
- Focus only on key issue or opportunity

Examples:
"High cancellation rate detected"
"Evening hours show peak demand"
"""
            expected_len = 2
        else:
            task_desc = """
Generate EXACTLY 3 insights in this order:
1. Trend insight
2. Problem insight
3. Recommendation

Each must be one sentence, clear and actionable.
"""
            expected_len = 3

        # -----------------------------
        # FINAL PROMPT
        # -----------------------------
        prompt = f"""
You are an expert business intelligence analyst for a salon.

Business Context:
- This salon operates on an appointment-based system.
- The services offered are: {available_services}.
- Your goal is to improve bookings, reduce cancellations, and increase revenue.

IMPORTANT:
- ONLY use the provided data.
- DO NOT assume any services not listed above.

Data:
- Total Bookings: {data.get('total_bookings')}
- Cancelled Bookings: {data.get('cancelled_bookings')}
- Cancellation Rate: {data.get('cancellation_rate')}%
- Service Performance:
{services_str}
- Peak Hours: {data.get('peak_hours')}

Task:
{task_desc}

Rules:
- Each insight must be exactly ONE sentence.
- If mode is "short":
  - Keep under 10 words.
  - No explanations
- Be specific and actionable.
- Do NOT hallucinate or assume missing data.

Output:
Return ONLY a valid JSON array of strings.
"""

        # -----------------------------
        # Gemini Call
        # -----------------------------
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config={"response_mime_type": "application/json"}
            )

            if not response or not response.text:
                return self._fallback(mode)

            # -----------------------------
            # JSON Parsing
            # -----------------------------
            try:
                insights = json.loads(response.text.strip())

                if isinstance(insights, list):
                    insights = insights[:expected_len]

                    # Extra safety for short mode
                    if mode == "short":
                        insights = [self._truncate_short(i) for i in insights]

                    self._set_cache(cache_key, insights)
                    return insights

            except json.JSONDecodeError:
                pass

            # -----------------------------
            # Backup Parsing
            # -----------------------------
            lines = [
                l.strip().lstrip("1234567890.- ")
                for l in response.text.split("\n")
                if l.strip()
            ]

            insights = lines[:expected_len] if lines else self._fallback(mode)

            if mode == "short":
                insights = [self._truncate_short(i) for i in insights]

            self._set_cache(cache_key, insights)
            return insights

        except Exception as e:
            print(f"Gemini Error: {str(e)}")
            return self._fallback(mode)

    # -----------------------------
    # Short Insight Enforcer
    # -----------------------------
    def _truncate_short(self, text: str) -> str:
        words = text.split()
        return " ".join(words[:10])

    # -----------------------------
    # Fallbacks
    # -----------------------------
    def _fallback(self, mode):
        if mode == "short":
            return [
                "High cancellation rate detected",
                "Limited service engagement observed"
            ]
        return [
            "Bookings show consistent demand patterns across key services.",
            "Cancellations may be affecting optimal utilization of available slots.",
            "Implementing reminders could improve revenue efficiency."
        ]


# Singleton instance
ai_service = AIService()