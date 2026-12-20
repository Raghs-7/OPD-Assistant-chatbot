"""Scope common English denials and historical references to one observation."""

import re

_BOUNDARY = re.compile(
    r"[.;!?\n]|\b(?:but|however|except|instead|although|yet|whereas)\b"
    r"|\b(?:says?|said|noticed|told me)\s+(?:that )?(?=(?:i|my)\b)"
    r"|\band\s+(?=sudden(?:ly)?\b)"
    r"|(?:,|\band\b)\s*(?=(?:i|my|she|he|they|now|today|currently|just|"
    r"feel|have|am|started|had|began)\b)"
)
_DENIAL = re.compile(
    r"\b(?:no(?! longer| idea| doubt)|not(?! sure| certain| only| responding| know| think)|"
    r"never|neither|without|den(?:y|ies|ied)|negative for|ruled out|free of|"
    r"(?:do|does|did|have|has|had|is|are|was|were|would)n'?t(?! think| know| sure))\b"
)
_FAMILY = re.compile(
    r"\b(?:family|mother|father|mom|mum|dad|brother|sister|grand\w+|"
    r"wife|husband|son|daughter|friend|he|she|his|her)\b"
)
_HISTORY = re.compile(
    r"\b(?:history of|as a (?:child|kid)|(?<!since )childhood|used to|in the past|previous history|"
    r"when i was (?:little|young|a child|\d+)|"
    r"(?:weeks?|months?|years?|decades?) (?:back|ago)|last (?:year|month)|in (?:19|20)\d\d)\b"
)
_RECENT = re.compile(
    r"\b(?:now|today|tonight|just|currently|again|yesterday|last night|"
    r"this (?:morning|evening|afternoon)|(?:minutes?|hours?) ago)\b"
)
_EDUCATIONAL = re.compile(
    r"^(?:what (?:is|are)(?: (?:a|an|the))?|what causes|define|tell me about|explain|how to prevent|"
    r"what if|if i (?:have|had)|can you explain)\b"
)
_TREATMENT = re.compile(r"\b(?:anti[ -]?|(?:medicine|medication|tablet|meds|pills) for(?: my)?)$")
_DIAGNOSIS = re.compile(r"^(?:disorder|medications?|medicines?|meds|tablets?|pills?)\b")


def allows_suggestion(text: str) -> bool:
    """Outside a known phrase be conservative before sending text for extraction."""
    normalized = text.lower().strip().replace("’", "'")
    return not any(
        pattern.search(normalized) for pattern in (_FAMILY, _HISTORY, _DENIAL, _EDUCATIONAL)
    )


def clause(text: str, start: int, end: int) -> tuple[str, str]:
    """Keep shared negation in lists while respecting a change of subject."""
    before = _BOUNDARY.split(text[:start].lower().replace("’", "'"))[-1]
    after = _BOUNDARY.split(text[end:].lower().replace("’", "'"), maxsplit=1)[0]
    return before.strip(), after.strip()


def is_reported(text: str, start: int, end: int, *, emergency: bool = False) -> bool:
    before, after = clause(text, start, end)
    if _EDUCATIONAL.search(before) or _DENIAL.search(before):
        return False
    if _TREATMENT.search(before) or _DIAGNOSIS.search(after):
        return False
    if re.match(r"^(?::\s*no\b|(?:is |are |was |were )?(?:absent|denied|ruled out)\b)", after):
        return False
    # A completed, recent episode still warrants a safety response. Someone
    # reporting a family member's *current* emergency should also get help.
    recent = _RECENT.search(before) or _RECENT.search(after)
    if not recent and (_HISTORY.search(before) or _HISTORY.search(after)):
        return False
    if _FAMILY.search(before):
        return emergency and bool(
            recent or re.search(r"\b(?:is|having|has just|suddenly)\b", before)
        )
    if not emergency and re.search(r"\bno longer\b", before):
        return False
    return True
