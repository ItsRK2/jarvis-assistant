# Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
"""Simple spoken timers and reminders. No model needed."""
import re
import threading

_UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600}

_PATTERNS = [
    re.compile(
        r"^(?:please )?remind me in (\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\s*(?:to |about |that )?(.*)$",
        re.I,
    ),
    re.compile(
        r"^(?:please )?(?:set |start )?(?:a )?timer (?:for )?(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\s*(.*)$",
        re.I,
    ),
    re.compile(
        r"^(?:please )?(?:set |start )?(?:a )?(\d+)\s*(second|sec|minute|min|hour|hr)\s*timer\b\s*(.*)$",
        re.I,
    ),
]


def _unit(word: str):
    word = word.lower().rstrip("s")
    for name, seconds in _UNITS.items():
        if word == name or word.startswith(name):
            return seconds
    return None


def _when(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} second" + ("" if seconds == 1 else "s")
    if seconds < 3600:
        minutes = seconds // 60
        return f"{minutes} minute" + ("" if minutes == 1 else "s")
    hours = seconds // 3600
    return f"{hours} hour" + ("" if hours == 1 else "s")


def parse(text: str):
    """Read 'remind me in 5 minutes to ...' or 'set a timer for 5 minutes'.

    Returns (seconds, message, spoken_reply) or None.
    """
    text = (text or "").strip().rstrip(".!?")
    for pattern in _PATTERNS:
        match = pattern.match(text)
        if not match:
            continue
        count = int(match.group(1))
        unit = _unit(match.group(2))
        if not unit or count <= 0:
            continue
        seconds = count * unit
        if seconds > 24 * 3600:
            continue
        message = (match.group(3) or "").strip(" ,.")
        reply = f"I will remind you in {_when(seconds)}." if message else f"Timer set for {_when(seconds)}."
        return seconds, message, reply
    return None


def schedule(seconds: int, message: str, fire) -> threading.Timer:
    """Call fire(message) after the delay. Runs in the background."""
    timer = threading.Timer(seconds, fire, args=(message,))
    timer.daemon = True
    timer.start()
    return timer
