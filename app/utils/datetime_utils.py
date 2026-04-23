import re
import dateparser
import pytz
from datetime import datetime, date, timedelta, time


# ─────────────────────────────────────────────────────────
# IST TIMEZONE — all date/time operations use this
# ─────────────────────────────────────────────────────────
IST = pytz.timezone("Asia/Kolkata")


def now_ist() -> datetime:
    """Return the current datetime in IST."""
    return datetime.now(IST)


def today_ist() -> date:
    """Return today's date in IST."""
    return now_ist().date()


# ─────────────────────────────────────────────────────────
# DATE NORMALIZATION
# ─────────────────────────────────────────────────────────
def normalize_date(date_str: str):
    """
    Converts natural language date → datetime.date (IST-aware)

    Examples:
    - "tomorrow" → date(2026, 4, 7)
    - "21 march" → date(2026, 3, 21)
    - "february 30" → None (invalid)
    """
    if not date_str:
        return None

    date_str = date_str.strip().lower()

    # ── Catch impossible dates BEFORE dateparser silently rounds them ──
    if _detect_impossible_date(date_str):
        print(f"⚠️ Impossible date rejected: {date_str}")
        return None

    # Use IST-aware base time for relative date resolution
    ist_now = now_ist()
    base_time = ist_now.replace(tzinfo=None)  # dateparser needs naive datetime

    parsed = dateparser.parse(
        date_str,
        settings={
            'PREFER_DATES_FROM': 'current_period',
            'RELATIVE_BASE': base_time,
        }
    )

    if not parsed:
        return None

    result = parsed.date()
    today = today_ist()

    # Guard: if the parsed date is in the past, try 'future' preference
    if result < today:
        parsed_future = dateparser.parse(
            date_str,
            settings={
                'PREFER_DATES_FROM': 'future',
                'RELATIVE_BASE': base_time,
            }
        )
        if parsed_future:
            result = parsed_future.date()

    return result


def _detect_impossible_date(date_str: str) -> bool:
    """
    Detect dates that can't exist, like Feb 30, Apr 31, etc.
    dateparser silently rounds these, so we catch them manually.
    """
    month_max_days = {
        'january': 31, 'jan': 31,
        'february': 29, 'feb': 29,
        'march': 31, 'mar': 31,
        'april': 30, 'apr': 30,
        'may': 31,
        'june': 30, 'jun': 30,
        'july': 31, 'jul': 31,
        'august': 31, 'aug': 31,
        'september': 30, 'sep': 30, 'sept': 30,
        'october': 31, 'oct': 31,
        'november': 30, 'nov': 30,
        'december': 31, 'dec': 31,
    }

    for month_name, max_days in month_max_days.items():
        if month_name in date_str:
            # "month day" pattern
            pattern = rf'{month_name}\s+(\d{{1,2}})'
            match = re.search(pattern, date_str)
            if match:
                day = int(match.group(1))
                if day > max_days or day < 1:
                    return True
                if month_name in ('february', 'feb') and day == 29:
                    year_match = re.search(r'(\d{4})', date_str)
                    year = int(year_match.group(1)) if year_match else now_ist().year
                    import calendar
                    if not calendar.isleap(year):
                        return True

            # "day month" pattern
            pattern2 = rf'(\d{{1,2}})\s+{month_name}'
            match2 = re.search(pattern2, date_str)
            if match2:
                day = int(match2.group(1))
                if day > max_days or day < 1:
                    return True

    return False


# ─────────────────────────────────────────────────────────
# TIME NORMALIZATION
# ─────────────────────────────────────────────────────────
def normalize_time(time_str: str):
    """
    Converts time → datetime.time (24-hour)
    Enforces HOURLY slots only (minutes=0).
    """
    if not time_str:
        return None

    time_str = time_str.strip().lower()
    parsed = dateparser.parse(time_str)

    if not parsed:
        return None

    # Enforce hourly slots for production consistency
    return parsed.time().replace(minute=0, second=0, microsecond=0)


# ─────────────────────────────────────────────────────────
# VALUE CLEANING
# ─────────────────────────────────────────────────────────
def clean_value(value):
    """
    Fixes LLM garbage values like "None", "null", "<none>", ""
    """
    if not value:
        return None

    value = str(value).strip().strip("<>\"'").strip()

    if value.lower() in ["none", "null", "", "n/a"]:
        return None

    return value


# ─────────────────────────────────────────────────────────
# SESSION NORMALIZATION
# ─────────────────────────────────────────────────────────
def normalize_datetime(session: dict):
    """
    Applies all normalization to session.

    Returns:
        dict with cleaned + normalized values (DATE + TIME objects)
    """
    return {
        "name": clean_value(session.get("name")),
        "service": clean_value(session.get("service")),
        "date": normalize_date(clean_value(session.get("date"))),
        "time": normalize_time(clean_value(session.get("time"))),
    }