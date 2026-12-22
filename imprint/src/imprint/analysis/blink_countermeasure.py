"""Task 24 Probe-blink countermeasure check over Task 23 summaries."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose, isfinite
from numbers import Integral, Real

from scipy.stats import fisher_exact

from imprint.analysis.blink import BlinkRatioResult, CategoryBlinkRatio
from imprint.analysis.results import RecognitionDecision
from imprint.config.settings import BlinkCorrectionSettings, ImprintConfig
from imprint.core import EventLabel

# Provisional: Probe and Irrelevance each need at least this many eligible trials.
# 10 matches bootstrap.minimum_probe_epochs, the Probe minimum Recognition already requires.
_MINIMUM_ELIGIBLE_TRIALS = 10


class BlinkCountermeasureStatus(str, Enum):
    """Evaluation state; unresolved states do not fabricate recognition decisions."""

    INCONCLUSIVE = "inconclusive"
    NOT_TRIGGERED = "not_triggered"
    INSUFFICIENT_DATA = "insufficient_data"
    CONFIGURATION_UNRESOLVED = "configuration_unresolved"


@dataclass(frozen=True)
class BlinkCountermeasureResult:
    """Task 24 check result and its auditable inputs/statistic."""

    status: BlinkCountermeasureStatus
    contingency_table: tuple[tuple[int, int], tuple[int, int]] | None
    probe_minus_irrelevance_difference: float | None
    difference_threshold: float
    fisher_pvalue: float | None
    fisher_alpha: float | None
    fisher_alternative: str | None
    difference_exceeds_threshold: bool | None
    fisher_significant: bool | None
    reason: str

    @property
    def recognition_decision(self) -> RecognitionDecision | None:
        """Return INCONCLUSIVE only when Task 24's joint rule is satisfied."""
        if self.status is BlinkCountermeasureStatus.INCONCLUSIVE:
            return RecognitionDecision.INCONCLUSIVE
        return None


def _make_result(
    status: BlinkCountermeasureStatus,
    reason: str,
    correction: BlinkCorrectionSettings,
    *,
    threshold: float,
    difference: float | None = None,
    table: tuple[tuple[int, int], tuple[int, int]] | None = None,
    pvalue: float | None = None,
    exceeds: bool | None = None,
    significant: bool | None = None,
) -> BlinkCountermeasureResult:
    """Build a result. Alpha and test direction always come from the configuration."""
    return BlinkCountermeasureResult(
        status=status,
        contingency_table=table,
        probe_minus_irrelevance_difference=difference,
        difference_threshold=threshold,
        fisher_pvalue=pvalue,
        fisher_alpha=correction.fisher_significance_level,
        fisher_alternative=correction.fisher_test_alternative,
        difference_exceeds_threshold=exceeds,
        fisher_significant=significant,
        reason=reason,
    )


def _counts_are_valid(probe: CategoryBlinkRatio, irrelevance: CategoryBlinkRatio) -> bool:
    """Counts must be non-negative integers, and eligible must equal positive plus negative."""
    for summary in (probe, irrelevance):
        counts = (
            summary.blink_positive_epochs,
            summary.blink_negative_epochs,
            summary.unusable_epochs,
            summary.eligible_epochs,
        )
        for count in counts:
            if isinstance(count, bool) or not isinstance(count, Integral) or count < 0:
                return False
        if summary.eligible_epochs != summary.blink_positive_epochs + summary.blink_negative_epochs:
            return False
    return True


def _are_finite_numbers(values: tuple[object, ...]) -> bool:
    """Every value must be a real, finite number (None and booleans are rejected)."""
    for value in values:
        if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)):
            return False
    return True


def _proportions_match_counts(
    probe: CategoryBlinkRatio, irrelevance: CategoryBlinkRatio, difference: float
) -> bool:
    """Task 23's proportions and difference must agree with its raw counts."""
    if probe.eligible_epochs == 0 or irrelevance.eligible_epochs == 0:
        return False

    expected_probe = probe.blink_positive_epochs / probe.eligible_epochs
    expected_irrelevance = irrelevance.blink_positive_epochs / irrelevance.eligible_epochs

    return all(
        isclose(float(actual), expected, rel_tol=1e-12, abs_tol=1e-12)
        for actual, expected in (
            (probe.blink_proportion, expected_probe),
            (irrelevance.blink_proportion, expected_irrelevance),
            (difference, expected_probe - expected_irrelevance),
        )
    )


def evaluate_blink_countermeasure(
    blink_result: BlinkRatioResult,
    *,
    config: ImprintConfig,
) -> BlinkCountermeasureResult:
    """Evaluate Task 24 using Task 23's counts, difference, and configured alpha.

    The Fisher table is ``((Probe blink+, Probe blink-),
    (Irrelevance blink+, Irrelevance blink-))``. Both alpha and test direction
    must be explicitly configured. Triggering requires a strict ratio
    difference above the Task 23 configured threshold and a Fisher p-value
    strictly below alpha. When either statistical policy setting is absent,
    no significance decision or recognition decision is returned. Target
    counts do not enter this comparison.
    """
    if not isinstance(blink_result, BlinkRatioResult):
        raise TypeError("blink_result must be a Task 23 BlinkRatioResult")
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")

    correction = config.blink_correction
    threshold = blink_result.ratio_difference_threshold

    # Step 1: both settings that turn the check on must be enabled.
    if not correction.compare_probe_irrelevance or not correction.require_significant_fisher_test:
        return _make_result(
            BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED,
            "Task 24 requires the Probe-Irrelevance comparison and Fisher significance check to be enabled.",
            correction,
            threshold=threshold,
        )

    # Step 2: Task 23 must supply a Probe and an Irrelevance summary.
    try:
        probe = blink_result.for_category(EventLabel.PROBE)
        irrelevance = blink_result.for_category(EventLabel.IRRELEVANCE)
    except StopIteration:
        return _make_result(
            BlinkCountermeasureStatus.INSUFFICIENT_DATA,
            "Task 23 result is missing a Probe or Irrelevance category summary.",
            correction,
            threshold=threshold,
        )

    # Step 3: the Task 23 numbers must be valid, consistent and numerous enough.
    difference = blink_result.probe_minus_irrelevance_difference
    proportions = (probe.blink_proportion, irrelevance.blink_proportion, difference, threshold)
    if (
        not _counts_are_valid(probe, irrelevance)
        or not _are_finite_numbers(proportions)
        or not _proportions_match_counts(probe, irrelevance, difference)
        or probe.eligible_epochs < _MINIMUM_ELIGIBLE_TRIALS
        or irrelevance.eligible_epochs < _MINIMUM_ELIGIBLE_TRIALS
        or not 0 <= threshold <= 1
    ):
        return _make_result(
            BlinkCountermeasureStatus.INSUFFICIENT_DATA,
            "Probe and Irrelevance must each have at least "
            f"{_MINIMUM_ELIGIBLE_TRIALS} valid eligible blink classifications.",
            correction,
            threshold=threshold,
            difference=difference,
        )

    # Step 4: the ratio difference must be above the threshold.
    table = (
        (probe.blink_positive_epochs, probe.blink_negative_epochs),
        (irrelevance.blink_positive_epochs, irrelevance.blink_negative_epochs),
    )
    if difference <= threshold:
        return _make_result(
            BlinkCountermeasureStatus.NOT_TRIGGERED,
            "Probe blink proportion does not exceed Irrelevance by more than the configured threshold.",
            correction,
            threshold=threshold,
            difference=difference,
            table=table,
            exceeds=False,
        )

    # Step 5: Fisher's test needs an explicit alpha and test direction.
    alpha = correction.fisher_significance_level
    alternative = correction.fisher_test_alternative
    if alpha is None or alternative is None:
        unresolved = []
        if alpha is None:
            unresolved.append("significance alpha")
        if alternative is None:
            unresolved.append("test alternative")
        return _make_result(
            BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED,
            f"Probe blink difference exceeds threshold, but Fisher {', '.join(unresolved)} is unspecified.",
            correction,
            threshold=threshold,
            difference=difference,
            table=table,
            exceeds=True,
        )

    # Step 6: run Fisher. Both conditions together make the result INCONCLUSIVE.
    fisher_pvalue = float(fisher_exact(table, alternative=alternative).pvalue)
    significant = fisher_pvalue < alpha
    if significant:
        status = BlinkCountermeasureStatus.INCONCLUSIVE
        reason = "Probe blink difference exceeds threshold and the configured Fisher test is significant."
    else:
        status = BlinkCountermeasureStatus.NOT_TRIGGERED
        reason = "Probe blink difference exceeds threshold, but the configured Fisher test is not significant."
    return _make_result(
        status,
        reason,
        correction,
        threshold=threshold,
        difference=difference,
        table=table,
        pvalue=fisher_pvalue,
        exceeds=True,
        significant=significant,
    )