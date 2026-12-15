"""Task 24 Probe-blink countermeasure check over Task 23 summaries."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose, isfinite
from numbers import Integral, Real

from scipy.stats import fisher_exact

from imprint.analysis.blink import BlinkRatioResult
from imprint.analysis.results import RecognitionDecision
from imprint.config.settings import ImprintConfig
from imprint.core import EventLabel

_MINIMUM_ELIGIBLE_TRIALS = 5  # Provisional until the protocol owner approves a minimum.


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
    if not correction.compare_probe_irrelevance or not correction.require_significant_fisher_test:
        return BlinkCountermeasureResult(
            status=BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED,
            contingency_table=None,
            probe_minus_irrelevance_difference=None,
            difference_threshold=blink_result.ratio_difference_threshold,
            fisher_pvalue=None,
            fisher_alpha=correction.fisher_significance_level,
            fisher_alternative=correction.fisher_test_alternative,
            difference_exceeds_threshold=None,
            fisher_significant=None,
            reason="Task 24 requires the Probe-Irrelevance comparison and Fisher significance check to be enabled.",
        )

    try:
        probe = blink_result.for_category(EventLabel.PROBE)
        irrelevance = blink_result.for_category(EventLabel.IRRELEVANCE)
    except StopIteration:
        return BlinkCountermeasureResult(
            status=BlinkCountermeasureStatus.INSUFFICIENT_DATA,
            contingency_table=None,
            probe_minus_irrelevance_difference=None,
            difference_threshold=blink_result.ratio_difference_threshold,
            fisher_pvalue=None,
            fisher_alpha=correction.fisher_significance_level,
            fisher_alternative=correction.fisher_test_alternative,
            difference_exceeds_threshold=None,
            fisher_significant=None,
            reason="Task 23 result is missing a Probe or Irrelevance category summary.",
        )
    difference = blink_result.probe_minus_irrelevance_difference
    counts = (
        probe.blink_positive_epochs,
        probe.blink_negative_epochs,
        probe.unusable_epochs,
        probe.eligible_epochs,
        irrelevance.blink_positive_epochs,
        irrelevance.blink_negative_epochs,
        irrelevance.unusable_epochs,
        irrelevance.eligible_epochs,
    )
    counts_valid = all(
        isinstance(count, Integral) and not isinstance(count, bool) and count >= 0
        for count in counts
    ) and (
        probe.eligible_epochs == probe.blink_positive_epochs + probe.blink_negative_epochs
        and irrelevance.eligible_epochs == irrelevance.blink_positive_epochs + irrelevance.blink_negative_epochs
    )
    threshold = blink_result.ratio_difference_threshold
    proportions_numeric = all(
        isinstance(value, Real) and not isinstance(value, bool) and isfinite(float(value))
        for value in (probe.blink_proportion, irrelevance.blink_proportion, difference, threshold)
    )
    proportions_consistent = False
    if counts_valid and proportions_numeric and probe.eligible_epochs and irrelevance.eligible_epochs:
        expected_probe = probe.blink_positive_epochs / probe.eligible_epochs
        expected_irrelevance = irrelevance.blink_positive_epochs / irrelevance.eligible_epochs
        proportions_consistent = (
            isclose(float(probe.blink_proportion), expected_probe, rel_tol=1e-12, abs_tol=1e-12)
            and isclose(float(irrelevance.blink_proportion), expected_irrelevance, rel_tol=1e-12, abs_tol=1e-12)
            and isclose(float(difference), expected_probe - expected_irrelevance, rel_tol=1e-12, abs_tol=1e-12)
        )
    if (
        not counts_valid
        or not proportions_numeric
        or not proportions_consistent
        or probe.eligible_epochs < _MINIMUM_ELIGIBLE_TRIALS
        or irrelevance.eligible_epochs < _MINIMUM_ELIGIBLE_TRIALS
        or probe.blink_proportion is None
        or irrelevance.blink_proportion is None
        or difference is None
        or not 0 <= threshold <= 1
    ):
        return BlinkCountermeasureResult(
            status=BlinkCountermeasureStatus.INSUFFICIENT_DATA,
            contingency_table=None,
            probe_minus_irrelevance_difference=difference,
            difference_threshold=threshold,
            fisher_pvalue=None,
            fisher_alpha=correction.fisher_significance_level,
            fisher_alternative=correction.fisher_test_alternative,
            difference_exceeds_threshold=None,
            fisher_significant=None,
            reason=(
                "Probe and Irrelevance must each have at least "
                f"{_MINIMUM_ELIGIBLE_TRIALS} valid eligible blink classifications."
            ),
        )

    table = (
        (probe.blink_positive_epochs, probe.blink_negative_epochs),
        (irrelevance.blink_positive_epochs, irrelevance.blink_negative_epochs),
    )
    difference_exceeds = difference > threshold
    alpha = correction.fisher_significance_level
    alternative = correction.fisher_test_alternative
    if not difference_exceeds:
        return BlinkCountermeasureResult(
            status=BlinkCountermeasureStatus.NOT_TRIGGERED,
            contingency_table=table,
            probe_minus_irrelevance_difference=difference,
            difference_threshold=threshold,
            fisher_pvalue=None,
            fisher_alpha=alpha,
            fisher_alternative=alternative,
            difference_exceeds_threshold=False,
            fisher_significant=None,
            reason="Probe blink proportion does not exceed Irrelevance by more than the configured threshold.",
        )
    if alpha is None or alternative is None:
        unresolved = []
        if alpha is None:
            unresolved.append("significance alpha")
        if alternative is None:
            unresolved.append("test alternative")
        return BlinkCountermeasureResult(
            status=BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED,
            contingency_table=table,
            probe_minus_irrelevance_difference=difference,
            difference_threshold=threshold,
            fisher_pvalue=None,
            fisher_alpha=alpha,
            fisher_alternative=alternative,
            difference_exceeds_threshold=True,
            fisher_significant=None,
            reason=f"Probe blink difference exceeds threshold, but Fisher {', '.join(unresolved)} is unspecified.",
        )

    fisher_pvalue = float(fisher_exact(table, alternative=alternative).pvalue)
    significant = fisher_pvalue < alpha

    if significant:
        status = BlinkCountermeasureStatus.INCONCLUSIVE
        reason = "Probe blink difference exceeds threshold and the configured Fisher test is significant."
    else:
        status = BlinkCountermeasureStatus.NOT_TRIGGERED
        reason = "Probe blink difference exceeds threshold, but the configured Fisher test is not significant."

    return BlinkCountermeasureResult(
        status=status,
        contingency_table=table,
        probe_minus_irrelevance_difference=difference,
        difference_threshold=threshold,
        fisher_pvalue=fisher_pvalue,
        fisher_alpha=alpha,
        fisher_alternative=alternative,
        difference_exceeds_threshold=difference_exceeds,
        fisher_significant=significant,
        reason=reason,
    )
