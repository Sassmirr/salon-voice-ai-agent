import re
from datetime import datetime, timedelta

SERVICES = ["haircut", "shave", "facial", "hair spa"]

def extract_service(text):
    for service in SERVICES:
        if service in text.lower():
            return service
    return None


def extract_time(text):
    text = text.lower()

    # match "5 pm", "5pm"
    match = re.search(r'(\d{1,2})\s?(am|pm)', text)
    if match:
        return match.group(0)

    # match "five pm", "five in the evening"
    word_to_num = {
        "one":1,"two":2,"three":3,"four":4,"five":5,"six":6,
        "seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12
    }

    for word, num in word_to_num.items():
        if word in text:
            if "evening" in text or "pm" in text:
                return f"{num} pm"
            if "morning" in text or "am" in text:
                return f"{num} am"

    return None


def extract_date(text):
    text = text.lower()

    if "today" in text:
        return datetime.now().strftime("%Y-%m-%d")

    if "tomorrow" in text:
        return (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    return None


def extract_intent(text):
    return {
        "service": extract_service(text),
        "date": extract_date(text),
        "time": extract_time(text)
    }