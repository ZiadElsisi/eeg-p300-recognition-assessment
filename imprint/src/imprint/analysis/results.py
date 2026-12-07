from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from imprint.analysis.blink_countermeasure import BlinkCountermeasureResult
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
    checks_dict: dict[str,CheckResult|None]
    investigation_required: bool
    recognition_rate: float| None
    total_rounds: int|None
    threshold: float|None
    blink_countermeasure_result: BlinkCountermeasureResult | None = None
    reaction_time_anomaly_result: ReactionTimeAnomalyResult | None = None
    initial_reaction_time_difference_result: InitialReactionTimeDifferenceResult | None = None
