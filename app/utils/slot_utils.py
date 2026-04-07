from datetime import datetime, timedelta, time, date
from app.utils.datetime_utils import now_ist, today_ist

# ✅ SALON BUSINESS HOURS
OPENING_TIME = time(10, 0)   # 10:00 AM
CLOSING_TIME = time(22, 0)   # 10:00 PM

# ✅ LAST BOOKING = 1 hour before closing
LAST_BOOKING_TIME = time(21, 0)  # 9:00 PM

# ✅ MAX DAYS IN ADVANCE (3-day window)
MAX_ADVANCE_DAYS = 3


def format_time_spoken(t):
    """Convert time object to speech-friendly string: '11 AM', '2:30 PM'"""
    if not t:
        return "unknown time"
    dt = datetime.combine(datetime.today(), t)
    hour = int(dt.strftime("%I"))  # removes leading zero reliably
    ampm = dt.strftime("%p")
    if t.minute == 0:
        return f"{hour} {ampm}"
    return f"{hour}:{dt.strftime('%M')} {ampm}"


def format_date_spoken(d):
    """Convert date object to speech-friendly string: 'March 30th'"""
    if not d:
        return "unknown date"

    day = d.day
    if 11 <= day <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")

    return d.strftime(f"%B {day}{suffix}")


def _get_max_booking_date():
    """Returns the latest date a customer can book (today + MAX_ADVANCE_DAYS - 1)."""
    return today_ist() + timedelta(days=MAX_ADVANCE_DAYS - 1)


def _format_booking_window():
    """Format the allowed booking window for speech."""
    today = today_ist()
    max_date = _get_max_booking_date()
    return f"today ({format_date_spoken(today)}) through {format_date_spoken(max_date)}"


def generate_daily_slots():
    """Generates all valid booking slots within business hours"""
    slots = []
    current = datetime.combine(datetime.today(), OPENING_TIME)
    end = datetime.combine(datetime.today(), LAST_BOOKING_TIME)

    while current <= end:
        slots.append(current.time())
        current += timedelta(hours=1)

    return slots


def is_within_business_hours(check_time):
    """Validates if time is within allowed booking window"""
    if not check_time:
        return False
    return OPENING_TIME <= check_time <= LAST_BOOKING_TIME


def is_valid_datetime(check_date, check_time):
    """
    Production-ready validation (IST-aware):
    ✔ Date is real (not None / impossible)
    ✔ Date is not in the past
    ✔ Date is within 3-day booking window
    ✔ Time is within business hours (10 AM - 9 PM)
    ✔ Same-day bookings need at least 1 hour notice
    """
    now = now_ist().replace(tzinfo=None)  # naive for comparison with naive date/time
    today = today_ist()

    # ── Date validation ──
    if not check_date:
        return False, "I couldn't understand the date. Could you say it again?"

    if not check_time:
        return False, "I didn't catch the time. What time would you prefer?"

    # Past date
    if check_date < today:
        return False, "That date has already passed. Would you like to book for today, tomorrow, or the day after?"

    # 3-day booking window
    max_date = _get_max_booking_date()
    if check_date > max_date:
        return False, (
            f"We take bookings up to {MAX_ADVANCE_DAYS} days in advance. "
            f"I can book you for {_format_booking_window()}. Which works?"
        )

    # ── Time validation ──
    # Business hours
    if not is_within_business_hours(check_time):
        return False, (
            f"We're open {format_time_spoken(OPENING_TIME)} to {format_time_spoken(LAST_BOOKING_TIME)}. "
            f"Would you like a slot within those hours?"
        )

    selected_datetime = datetime.combine(check_date, check_time)

    # Past time (today)
    if selected_datetime < now:
        # Find next valid slot
        next_valid = _get_next_valid_time(now)
        if next_valid:
            return False, f"That time has passed. I can book you from {format_time_spoken(next_valid)} onwards today."
        return False, "All slots for today have passed. How about tomorrow?"

    # Same-day: at least 1 hour buffer
    if check_date == today:
        buffer_time = now + timedelta(hours=1)
        if selected_datetime < buffer_time:
            next_valid = _get_next_valid_time(buffer_time)
            if next_valid:
                return False, f"That's a bit too soon. The earliest I can book today is {format_time_spoken(next_valid)}."
            return False, "No more slots available today with enough lead time. How about tomorrow?"

    return True, None


def _get_next_valid_time(after_dt: datetime):
    """Find the next bookable slot time after a given datetime."""
    slots = generate_daily_slots()
    for slot in slots:
        slot_dt = datetime.combine(after_dt.date(), slot)
        if slot_dt > after_dt:
            return slot
    return None