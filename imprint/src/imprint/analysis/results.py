from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from imprint.analysis.blink_countermeasure import BlinkCountermeasureResult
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
    checks_dict: dict[str,CheckResult|None]
    investigation_required: bool
    recognition_rate: float| None
    total_rounds: int|None
    threshold: float|None
    blink_countermeasure_result: BlinkCountermeasureResult | None = None
