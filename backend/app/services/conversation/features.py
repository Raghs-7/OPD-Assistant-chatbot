"""Narrow English parsers. Return missing values instead of guessing on unclear input."""

import re

from .models import Frequency

_WORDS = "one two three four five six seven eight nine ten".split()
_COUNT = rf"(?:\d+|{'|'.join(_WORDS)})"
_PERIOD = r"(?:hours?|hrs?|days?|weeks?|wks?|months?|years?|minutes?|mins?)"

_DURATION = re.compile(
    rf"\b(?:(?:{_COUNT}|an?|(?:a )?few|several|a couple of)\s*{_PERIOD}(?! old)"
    r"|(?:since )?(?:yesterday|today|this (?:morning|afternoon|evening)|last night)"
    r"|since (?:mon|tues|wednes|thurs|fri|satur|sun)day|just now)\b",
    re.I,
)
_RATE = re.compile(
    rf"\b(?:(?:once|twice|{_COUNT}\s*(?:times?|[x×]))\s*(?:/|a|an|per|each|every|in a)\s*{_PERIOD}"
    rf"|(?:every|each)\s+(?:(?:{_COUNT}|other)\s+)?{_PERIOD}|hourly|daily|weekly|monthly)\b",
    re.I,
)
_CATEGORIES: dict[Frequency, str] = {
    "Rarely": r"rare(?:ly)?|seldom",
    "Occasionally": r"occasional(?:ly)?|sometimes",
    "Frequently": r"frequent(?:ly)?|often",
    "All the time": r"all the time|constant(?:ly)?|continuous(?:ly)?|always",
}


def frequency(text: str) -> tuple[Frequency | None, str | None]:
    categories = [
        key for key, pattern in _CATEGORIES.items() if re.search(rf"\b({pattern})\b", text, re.I)
    ]
    rates = _RATE.findall(text)
    if len(categories) > 1 or len(rates) > 1 or re.search(r"\bnot\b", text, re.I):
        return None, None
    return (categories[0] if categories else None, rates[0] if rates else None)


def duration(text: str) -> str | None:
    # A frequency such as "twice a week" must not become a duration of "a week".
    if re.search(r"\bnot\b|\d\s*(?:to|[-./])\s*\d+\s*" + _PERIOD, text, re.I):
        return None
    found = _DURATION.findall(_RATE.sub(" ", text))
    return found[0] if len(found) == 1 else None


def severity(text: str, *, standalone: bool) -> int | None:
    value = _DURATION.sub(" ", _RATE.sub(" ", text.lower().replace("’", "'"))).strip(" .,!?")
    numbers = re.findall(rf"\b{_COUNT}\b", value)
    if re.search(r"[-+]\d|\d\.\d|\bnot\b", value):
        return None
    rated = re.search(rf"\b({_COUNT})\s*(?:/|out of)\s*(?:ten|10)\b", value)
    if rated and len(numbers) == 2:
        number = rated[1]
    elif len(numbers) == 1 and (
        (standalone and re.fullmatch(rf"(?:a )?{_COUNT}", value))
        or re.search(rf"\b(?:is|at|of|severity|rate it|it's)\s+(?:a )?{_COUNT}$", value)
    ):
        number = numbers[0]
    else:
        return None
    if number in _WORDS:
        return _WORDS.index(number) + 1
    if len(number) <= 2 and 1 <= int(number) <= 10:
        return int(number)
    return None
