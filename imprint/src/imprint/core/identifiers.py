"""Validation helpers for values visible to the production pipeline."""

from __future__ import annotations


# Participant-condition labels that must never appear in production-visible text.
# Defined here so that core does not depend on the evaluation package.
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
    """Reject text that contains a known participant-condition label.

    Matching ignores letter case, separators and punctuation, so a value such
    as ``subject-INATTENTIVE-01`` is rejected. A label is also detected when it
    is part of a longer word.

    Args:
        value: The text to validate.
        field: The name of the field, used in error messages.

    Raises:
        TypeError: If ``value`` is not a string.
        ValueError: If ``value`` contains a participant-condition label.
    """
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string")

    normalized_value = "".join(
        character for character in value.casefold() if character.isalnum()
    )

    for condition_token in _CONDITION_TOKENS:
        if condition_token in normalized_value:
            raise ValueError(f"{field} must not encode a participant condition")
