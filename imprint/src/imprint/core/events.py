"""Shared event contract carried by continuous recordings."""

from dataclasses import dataclass
from enum import Enum
import math
from numbers import Integral, Real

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


class ReactionTimeEventKind(str, Enum):
    STIMULUS = "stimulus"
    RESPONSE = "response"
    OTHER = "other"


@dataclass(frozen=True)
class ReactionTimeEvent:
    """One source event, retaining identity and original timing metadata.

    ``stimulus_identity`` and ``response_identity`` preserve the source event
    code (for ERP Core P3, the TSV ``value`` column). Invalid optional fields
    are represented as ``None`` and described in ``issues`` by adapters.
    """

    participant_id: str
    event_id: str
    event_kind: ReactionTimeEventKind
    onset_s: float | None
    duration_s: float | None
    sample_index: int | None
    trial_type: str
    stimulus_identity: str | None = None
    stim_file: str | None = None
    response_identity: str | None = None
    response_correct: bool | None = None
    raw_value: str = ""
    issues: tuple[str, ...] = ()
    category: EventLabel | None = None

    def __post_init__(self) -> None:
        for name in ("participant_id", "event_id", "trial_type"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if not isinstance(self.event_kind, ReactionTimeEventKind):
            raise TypeError("event_kind must be a ReactionTimeEventKind")
        if self.category is not None and not isinstance(self.category, EventLabel):
            raise TypeError("category must be an EventLabel or None")
        for name in ("stimulus_identity", "stim_file", "response_identity", "raw_value"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{name} must be a string or None")
        for name in ("onset_s", "duration_s"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(float(value))
                or value < 0
            ):
                raise ValueError(f"{name} must be a finite non-negative value or None")
        if self.sample_index is not None and (
            isinstance(self.sample_index, bool)
            or not isinstance(self.sample_index, Integral)
            or self.sample_index < 0
        ):
            raise ValueError("sample_index must be a non-negative integer or None")
        if self.response_correct is not None and not isinstance(self.response_correct, bool):
            raise TypeError("response_correct must be bool or None")
        if not isinstance(self.issues, tuple) or any(not isinstance(issue, str) for issue in self.issues):
            raise TypeError("issues must be a tuple of strings")
