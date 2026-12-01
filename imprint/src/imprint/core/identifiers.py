"""Validation helpers for values visible to the production pipeline."""

from __future__ import annotations


# Keep evaluation labels out of core data contracts without importing the
# evaluation package into production-facing modules.
_CONDITION_TOKENS = (
    "knowing",
    "knows",
    "innocent",
    "doesnotknow",
    "countermeasures",
    "inattentive",
    "deliberateprobeblinkers",
)


def validate_observable_text(value: str, *, field: str) -> None:
    """Reject text that embeds one of the known participant-condition labels.

    Separators and punctuation are ignored so values such as
    ``subject-INATTENTIVE-01`` are rejected as well.
    """
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string")
    normalized = "".join(character for character in value.casefold() if character.isalnum())
    if any(token in normalized for token in _CONDITION_TOKENS):
        raise ValueError(f"{field} must not encode a participant condition")
