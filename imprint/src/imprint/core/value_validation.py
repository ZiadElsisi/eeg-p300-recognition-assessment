"""Shared checks used across Imprint: numbers from the settings, and text that must not reveal a participant's condition."""

from __future__ import annotations

import math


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
    for label in _CONDITION_TOKENS:
        if label in normalized:
            raise ValueError(f"{field} must not encode a participant condition (found '{label}')")


def finite_real (name: str, value ) :
    """check that the value is real and finite value"""

    if  type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return value


def fraction(name, value):
    """Check that The value ranges between 0 and 1"""

    if not 0 <= finite_real(name, value) <= 1:
        raise ValueError(f"{name} must be between 0 and 1")
    return value


def positive_int(name: str, value: object) -> int:
    """check that the value is Positive Integer"""

    if not (type(value) == int)  or (value <= 0) :
        raise ValueError(f"{name} must be a positive integer")
    return int(value)
