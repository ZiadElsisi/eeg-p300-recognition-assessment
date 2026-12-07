from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .p300 import P300MeasurementSet

if TYPE_CHECKING:
    from imprint.analysis.blink_countermeasure import (
        BlinkCountermeasureResult,
    )


class RecognitionDecision(Enum):
    RECOGNISE = "recognise"
    NOT_RECOGNISE = "doesn't recognise"
    INCONCLUSIVE = "inconclusive"


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    measured_value: float | int | None
    threshold: float | int | None
    reason: str


@dataclass(frozen=True)
class BootstrapRoundResult:
    """Represents the results of one sampling round."""

    round_number: int
    first_mean: float
    second_mean: float
    difference: float
    first_exceeds_second: bool


@dataclass(frozen=True)
class BootstrapResult:
    """Represents the complete results of all sampling rounds."""

    rounds: tuple[BootstrapRoundResult, ...]
    iterations: int
    seed: int
    sample_count_per_group: int
    resampling_method: str


@dataclass(frozen=True)
class RecognitionResult:
    """Represents the outcome of the P300 recognition decision."""

    result: RecognitionDecision | None
    checks_dict: dict[str, CheckResult | None]
    investigation_required: bool
    recognition_rate: float | None
    total_rounds: int | None
    threshold: float | None
    blink_countermeasure_result: BlinkCountermeasureResult | None = None


@dataclass(frozen=True)
class ParticipantAnalysisResult:
    """Collect the analysis results for one participant."""

    participant_id: str
    p300_measurements: P300MeasurementSet
    recognition: RecognitionResult

    def __post_init__(self) -> None:
        """Ensure all measurements belong to the same participant."""

        for measurement in self.p300_measurements.measurements:
            if measurement.participant_id != self.participant_id:
                raise ValueError(
                    "Measurement belongs to a different participant."
                )

        for exclusion in self.p300_measurements.exclusions:
            if exclusion.participant_id != self.participant_id:
                raise ValueError(
                    "Excluded epoch belongs to a different participant."
                )

    @property
    def valid_measurement_count(self) -> int:
        return len(self.p300_measurements.measurements)

    @property
    def excluded_measurement_count(self) -> int:
        return len(self.p300_measurements.exclusions)