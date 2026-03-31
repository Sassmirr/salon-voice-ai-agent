"""
Name validation utility — shared across conversation_service and stream_controller.
Rejects non-human names like numbers, phrases, and garbage from STT/LLM.
"""
import re

_NAME_PATTERN = re.compile(r'^[a-zA-Z][a-zA-Z\s\.\-\']{0,28}[a-zA-Z]?$')

_NUMBER_WORDS = frozenset({
    "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
    "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred",
    "thousand", "zero",
})

# Common STT/LLM garbage that should never be a name
_REJECT_WORDS = frozenset({
    "yes", "no", "okay", "ok", "sure", "yeah", "yep", "nope",
    "cancel", "book", "booking", "appointment", "pm", "am",
    "today", "tomorrow", "hello", "hi", "hey", "bye", "thanks",
})


def is_valid_name(name: str) -> bool:
    """Validate that a string looks like a real person name.

    Rules:
    - Alphabetic (spaces, hyphens, apostrophes allowed)
    - 2-30 characters
    - Max 3 words (e.g., "Samir", "John Doe", "Mary Jane Smith")
    - No digits
    - Not made of number words ("seventy eight")
    - Not common STT garbage ("yes", "okay", "pm")
    """
    if not name or len(name.strip()) < 2:
        return False

    name = name.strip()

    # Reject digits
    if any(c.isdigit() for c in name):
        return False

    words = name.lower().split()

    # Max 3 words
    if len(words) > 3:
        return False

    # Reject if ALL words are number words
    if set(words).issubset(_NUMBER_WORDS):
        return False

    # Reject if any word is common garbage
    if set(words) & _REJECT_WORDS:
        return False

    # Must match alphabetic pattern
    return bool(_NAME_PATTERN.match(name))
