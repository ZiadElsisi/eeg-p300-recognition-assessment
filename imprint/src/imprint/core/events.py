"""Shared event contract carried by continuous recordings."""

from dataclasses import dataclass
from enum import Enum
import math

from .value_validation import validate_observable_text


# Inherits from str, so each member also behaves as a plain string.
class EventLabel(str, Enum):
    """Available stimulus categories in the CIT experiment."""

    PROBE = "PROBE"
    IRRELEVANCE = "IRRELEVANCE"
    TARGET = "TARGET"


# Shared check for all identifier fields.
def _validate_identifier(value: str, field_name: str) -> None:
    """Require a non-blank string that does not reveal the participant condition."""
    # Reject non-strings, empty strings, and whitespace-only strings.
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} cannot be empty")
    # Make sure the ID does not leak the participant condition.
    validate_observable_text(value, field=field_name)


# frozen=True makes events read-only after creation.
@dataclass(frozen=True)
class StimulusEvent:
    """Represent one stimulus event in a continuous EEG recording."""

    # Identifiers for the participant, trial, and block.
    participant_id: str
    trial_id: str
    block_id: str
    # Stimulus category: PROBE, IRRELEVANCE, or TARGET.
    label: EventLabel
    # Stimulus onset, in seconds and as a sample position.
    onset_time_s: float
    sample_index: int
    # Optional picture ID; falls back to trial_id when not given.
    stimulus_id: str | None = None

    def __post_init__(self) -> None:
        """Validate all fields and resolve a missing stimulus_id."""
        # Step 1: validate the required identifiers.
        for field_name in ("participant_id", "trial_id", "block_id"):
            _validate_identifier(getattr(self, field_name), field_name)

        # Step 2: resolve and validate stimulus_id.
        # Older callers without item-level identity retain a usable ID; the
        # session scheduler supplies a repeated ID for each picture explicitly.
        stimulus_id = self.trial_id if self.stimulus_id is None else self.stimulus_id
        _validate_identifier(stimulus_id, "stimulus_id")
        # A frozen dataclass does not allow normal attribute assignment.
        object.__setattr__(self, "stimulus_id", stimulus_id)

        # Step 3: the label must be an EventLabel member, not a plain string.
        if not isinstance(self.label, EventLabel):
            raise ValueError("label must be an EventLabel value")

        # Step 4: validate the onset time.
        # bool is excluded explicitly because it is a subclass of int.
        is_number = isinstance(self.onset_time_s, (int, float)) and not isinstance(
            self.onset_time_s, bool
        )
        if not is_number or not math.isfinite(self.onset_time_s) or self.onset_time_s < 0:
            raise ValueError("onset_time_s must be a finite non-negative number")

        # Step 5: validate the sample index (again excluding bool).
        is_integer = isinstance(self.sample_index, int) and not isinstance(
            self.sample_index, bool
        )
        if not is_integer or self.sample_index < 0:
            raise ValueError("sample_index must be a non-negative integer")
