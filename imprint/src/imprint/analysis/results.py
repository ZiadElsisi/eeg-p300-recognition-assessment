from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .p300 import P300MeasurementSet
from .blink import BlinkRatioResult
from ..processing.artifact_rejection import ArtifactRejectionResult

if TYPE_CHECKING:
    from imprint.analysis.blink_countermeasure import (
        BlinkCountermeasureResult,
    )
    from imprint.analysis.reaction_time import (
        InitialReactionTimeDifferenceResult,
        ReactionTimeAnomalyResult,
    )


class RecognitionDecision(Enum):
    RECOGNISE = "recognise"
    NOT_RECOGNISE = "doesn't recognise"
    INCONCLUSIVE = "inconclusive"


class CheckStatus(str, Enum):
    """Distinguish evaluated checks from checks that lacked usable data."""

    PASSED = "passed"
    DETECTED = "detected"
    INSUFFICIENT_DATA = "insufficient_data"
    CONFIGURATION_UNRESOLVED = "configuration_unresolved"


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one analysis check.

    ``status`` is optional for compatibility with existing result construction;
    checks that need to distinguish a detection from unavailable data can set it.
    """

    passed: bool
    measured_value: float | int | None
    threshold: float | int | None
    reason: str
    status: CheckStatus | None = None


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
    reaction_time_anomaly_result: ReactionTimeAnomalyResult | None = None
    initial_reaction_time_difference_result: InitialReactionTimeDifferenceResult | None = None


@dataclass(frozen=True)
class ParticipantAnalysisResult:
    """Collect the analysis results for one participant."""

    participant_id: str
    p300_measurements: P300MeasurementSet
    recognition: RecognitionResult

    artifact_rejection: ArtifactRejectionResult | None = None
    blink_ratio_result: BlinkRatioResult | None = None
    eog_regression_applied: bool | None = None
    recording_quality: bool | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.participant_id, str) or not self.participant_id.strip():
            raise ValueError("participant_id cannot be empty")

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

        if self.artifact_rejection is not None:
            events = self.artifact_rejection.accepted.events

            for event in events:
                if event.participant_id != self.participant_id:
                    raise ValueError(
                        "Accepted epoch belongs to a different participant."
                    )

            for rejected in self.artifact_rejection.rejected:
                if rejected.event.participant_id != self.participant_id:
                    raise ValueError(
                        "Rejected epoch belongs to a different participant."
                    )

        if self.blink_ratio_result is not None:
            for item in self.blink_ratio_result.event_results:
                if item.event.participant_id != self.participant_id:
                    raise ValueError(
                        "Blink result belongs to a different participant."
                    )

    @property
    def valid_measurement_count(self) -> int:
        return len(self.p300_measurements.measurements)

    @property
    def excluded_measurement_count(self) -> int:
        return len(self.p300_measurements.exclusions)

    @property
    def rejected_epoch_count(self) -> int | None:
        if self.artifact_rejection is None:
            return None

        return self.artifact_rejection.rejected_count
