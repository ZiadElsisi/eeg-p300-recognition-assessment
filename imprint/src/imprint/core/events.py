"""defines what a picture event is. Every time a picture is shown, when it appeared and where it is in the signal. """

from dataclasses import dataclass
from enum import Enum
import math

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
