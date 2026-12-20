"""Deterministic recognition of patient-reported symptoms."""

import re
from collections.abc import Iterator

from .context import is_reported
from .en import SYMPTOMS

_NAMES = tuple(SYMPTOMS)
_VOCABULARY = re.compile(
    r"\b(?:" + "|".join(f"({pattern})" for pattern in SYMPTOMS.values()) + r")\b",
    re.IGNORECASE,
)


def iter_mentions(text: str) -> Iterator[tuple[str, int, int]]:
    """Yield all symptom labels with original [start, end) offsets, even when denied."""
    normalized = text.replace("’", "'").replace("‑", "-")
    for match in _VOCABULARY.finditer(normalized):
        assert match.lastindex is not None
        yield _NAMES[match.lastindex - 1], match.start(), match.end()


def mentioned_symptoms(text: str) -> list[str]:
    """All distinct labels in reading order, for handling corrections."""
    return list(dict.fromkeys(label for label, _, _ in iter_mentions(text)))


def extract_symptoms(text: str) -> list[str]:
    """Keep positive observations in reading order. Do not infer diagnoses."""
    return list(
        dict.fromkeys(
            label for label, start, end in iter_mentions(text) if is_reported(text, start, end)
        )
    )
