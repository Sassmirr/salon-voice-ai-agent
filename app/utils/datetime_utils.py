import re
import dateparser
from datetime import datetime, date, timedelta


def normalize_date(date_str: str):
    """
    Converts natural language date → datetime.date
    WITH validation for impossible dates (e.g. Feb 30)

    Examples:
    - "tomorrow" → date(2026, 3, 31)
    - "21 march" → date(2026, 3, 21)
    - "february 30" → None (invalid)
    """

    if not date_str:
        return None

    date_str = date_str.strip().lower()

    # ─── Catch impossible dates BEFORE dateparser silently rounds them ───
    # Extract day number from strings like "february 30", "feb 30 2026"
    impossible = _detect_impossible_date(date_str)
    if impossible:
        print(f"⚠️ Impossible date rejected: {date_str}")
        return None

    # Use 'current_period' instead of 'future' to prevent
    # "March 31st" on March 31st from jumping to next year
    parsed = dateparser.parse(
        date_str,
        settings={
            'PREFER_DATES_FROM': 'current_period',
            'RELATIVE_BASE': datetime.now(),
        }
    )

    if not parsed:
        return None

    result = parsed.date()
    today = date.today()

    # Guard: if the parsed date is in the past (before today),
    # try again with 'future' preference for relative dates
    if result < today:
        parsed_future = dateparser.parse(
            date_str,
            settings={
                'PREFER_DATES_FROM': 'future',
                'RELATIVE_BASE': datetime.now(),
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
    # Map month names/abbreviations to max days
    month_max_days = {
        'january': 31, 'jan': 31,
        'february': 29, 'feb': 29,  # max 29 (leap year check done separately)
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

    # Try to find "month day" pattern
    for month_name, max_days in month_max_days.items():
        if month_name in date_str:
            # Find the day number after the month name
            pattern = rf'{month_name}\s+(\d{{1,2}})'
            match = re.search(pattern, date_str)
            if match:
                day = int(match.group(1))
                if day > max_days or day < 1:
                    return True
                # Extra check: Feb 29 only in leap years
                if month_name in ('february', 'feb') and day == 29:
                    # Extract year if present
                    year_match = re.search(r'(\d{4})', date_str)
                    year = int(year_match.group(1)) if year_match else datetime.now().year
                    import calendar
                    if not calendar.isleap(year):
                        return True

    # Also check "day month" pattern (e.g., "30 february")
    for month_name, max_days in month_max_days.items():
        if month_name in date_str:
            pattern = rf'(\d{{1,2}})\s+{month_name}'
            match = re.search(pattern, date_str)
            if match:
                day = int(match.group(1))
                if day > max_days or day < 1:
                    return True

    return False


def normalize_time(time_str: str):
    """
    Converts time → datetime.time (24-hour)

    Examples:
    - "5pm" → time(17, 0)
    - "10:30 am" → time(10, 30)
    """

    if not time_str:
        return None

    time_str = time_str.strip().lower()

    parsed = dateparser.parse(time_str)

    if not parsed:
        return None

    return parsed.time().replace(second=0, microsecond=0)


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


def normalize_datetime(session: dict):
    """
    Applies all normalization to session

    Returns:
        dict with cleaned + normalized values (DATE + TIME objects)
    """

    return {
        "name": clean_value(session.get("name")),
        "service": clean_value(session.get("service")),
        "date": normalize_date(clean_value(session.get("date"))),
        "time": normalize_time(clean_value(session.get("time"))),
    }