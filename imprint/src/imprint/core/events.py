"""defines what a picture event is. Every time a picture is shown, when it appeared and where it is in the signal. """

from dataclasses import dataclass
from enum import Enum
import math
from numbers import Integral, Real

from .value_validation import validate_observable_text


class EventLabel(str, Enum):
    """Available stimulus categories in the CIT experiment."""

    PROBE = "PROBE"
    IRRELEVANCE = "IRRELEVANCE"
    TARGET = "TARGET"


@dataclass(frozen=True)
class StimulusEvent:
    """Represent one stimulus event in a continuous EEG recording."""

    participant_id: str
    trial_id: str
    block_id: str
    label: EventLabel
    onset_time_s: float
    sample_index: int
    stimulus_id: str | None = None

    def __post_init__(self) -> None:
        """ Check that ("participant_id", "trial_id", "block_id") are valid strings without embedding any ground truth"""
        for name in ("participant_id", "trial_id", "block_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} cannot be empty")
            validate_observable_text(value, field=name)

        # If there is no stimulus id is given to the constructor set the trial id as the stimulus id
        stimulus_id = self.trial_id if self.stimulus_id is None else self.stimulus_id
        if not isinstance(stimulus_id, str) or not stimulus_id.strip():
            raise ValueError("stimulus_id cannot be empty")
        validate_observable_text(stimulus_id, field="stimulus_id")
        object.__setattr__(self, "stimulus_id", stimulus_id) ## Because the Class is frozen we set attribute using __setattr__

        if not isinstance(self.label, EventLabel):
            raise ValueError("label must be an EventLabel value")
        if (
            isinstance(self.onset_time_s, bool) ## boolean value
            or not isinstance(self.onset_time_s, (int, float))  # Not number
            or not math.isfinite(self.onset_time_s) ## not finite
            or self.onset_time_s < 0 ## not positive
        ):
            raise ValueError("onset_time_s must be a finite non-negative number")

        if isinstance(self.sample_index, bool) or not isinstance(self.sample_index, int) or self.sample_index < 0:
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
