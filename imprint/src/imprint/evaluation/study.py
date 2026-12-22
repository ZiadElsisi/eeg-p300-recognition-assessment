"""Study-level evaluation of participant recognition outcomes."""

from __future__ import annotations

from math import sqrt
from typing import Iterable

from imprint.analysis.results import (
    ParticipantAnalysisResult,
    RecognitionDecision,
)

from .ground_truth import (
    ParticipantCohort,
    ParticipantCondition,
)


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    """Return None when a ratio is undefined."""

    if denominator == 0:
        return None

    return numerator / denominator


def _wilson_interval(successes: int, total: int) -> dict | None:
    """Calculate a 95% Wilson confidence interval."""

    if total == 0:
        return None

    # Z-score for a 95% confidence interval
    z = 1.959963984540054
    z_squared = z ** 2

    proportion = successes / total
    denominator = 1 + z_squared / total

    # Calculate the center of the interval
    center = (proportion + z_squared / (2 * total)) / denominator

    # Calculate the margin of error
    variance = proportion * (1 - proportion) / total
    adjustment = z_squared / (4 * total ** 2)

    margin = z * sqrt(variance + adjustment) / denominator

    return {
        "lower": max(0.0, center - margin),
        "upper": min(1.0, center + margin),
    }


def _empty_counts() -> dict:
    """Create an empty participant outcome summary."""

    return {
        "total": 0,
        "recognise": 0,
        "not_recognise": 0,
        "inconclusive": 0,
        "unresolved": 0,
        "missing": 0,
        "investigation_required": 0,
    }


def _summarize_counts(counts: dict) -> dict:
    """Calculate participant outcome counts and rates."""

    total = counts["total"]
    analysed = total - counts["missing"]
    conclusive = counts["recognise"] + counts["not_recognise"]

    summary = counts.copy()

    summary["analysed"] = analysed
    summary["conclusive"] = conclusive
    summary["analysis_coverage"] = _safe_ratio(analysed, total)
    summary["conclusive_rate"] = _safe_ratio(conclusive, total)

    # Calculate the rate of each outcome
    outcomes = [
        "recognise",
        "not_recognise",
        "inconclusive",
        "unresolved",
        "missing",
    ]

    for outcome in outcomes:
        summary[f"{outcome}_rate"] = _safe_ratio(
            counts[outcome], total
        )

    # Only analysed participants can require investigation
    summary["investigation_rate"] = _safe_ratio(
        counts["investigation_required"], analysed
    )

    return summary


def _calculate_binary_metrics(condition_counts: dict) -> dict:
    """Calculate binary metrics for KNOWING and INNOCENT participants."""

    knowing = condition_counts[ParticipantCondition.KNOWING]
    innocent = condition_counts[ParticipantCondition.INNOCENT]

    # Confusion matrix
    tp = knowing["recognise"]
    fn = knowing["not_recognise"]
    tn = innocent["not_recognise"]
    fp = innocent["recognise"]

    # Total participants and conclusive decisions
    binary_total = knowing["total"] + innocent["total"]
    conclusive_total = tp + tn + fp + fn

    # Track participants without a conclusive decision
    binary_inconclusive = (
        knowing["inconclusive"] + innocent["inconclusive"]
    )

    binary_unresolved = (
        knowing["unresolved"] + innocent["unresolved"]
    )

    binary_missing = knowing["missing"] + innocent["missing"]

    return {
        "total_participants": binary_total,
        "conclusive_participants": conclusive_total,
        "inconclusive_participants": binary_inconclusive,
        "unresolved_participants": binary_unresolved,
        "missing_participants": binary_missing,

        "confusion_matrix": {
            "tp": tp,
            "tn": tn,
            "fp": fp,
            "fn": fn,
        },

        # Classification metrics use conclusive decisions only
        "accuracy": _safe_ratio(tp + tn, conclusive_total),
        "sensitivity": _safe_ratio(tp, tp + fn),
        "specificity": _safe_ratio(tn, tn + fp),
        "precision": _safe_ratio(tp, tp + fp),
        "f1_score": _safe_ratio(2 * tp, 2 * tp + fp + fn),
        "false_positive_rate": _safe_ratio(fp, fp + tn),
        "false_negative_rate": _safe_ratio(fn, fn + tp),

        # Coverage and non-conclusive outcome rates
        "conclusive_coverage": _safe_ratio(
            conclusive_total, binary_total
        ),
        "inconclusive_rate": _safe_ratio(
            binary_inconclusive, binary_total
        ),
        "unresolved_rate": _safe_ratio(
            binary_unresolved, binary_total
        ),
        "missing_rate": _safe_ratio(
            binary_missing, binary_total
        ),

        # 95% confidence intervals
        "confidence_intervals_95": {
            "accuracy": _wilson_interval(tp + tn, conclusive_total),
            "sensitivity": _wilson_interval(tp, tp + fn),
            "specificity": _wilson_interval(tn, tn + fp),
            "precision": _wilson_interval(tp, tp + fp),
        },
    }


def evaluate_study(
    results: Iterable[ParticipantAnalysisResult],
    cohort: ParticipantCohort,
) -> dict:
    """Compare participant recognition outcomes with ground truth.

    Binary metrics are calculated only for KNOWING and INNOCENT
    participants with conclusive decisions.

    Other conditions are summarized separately.
    """

    if not isinstance(cohort, ParticipantCohort):
        raise TypeError("cohort must be a ParticipantCohort instance")

    # Collect valid participant IDs
    participant_ids = set()

    for participant in cohort.participants:
        participant_ids.add(participant.participant_id)

    # Validate and organize results by participant ID
    results_by_id = {}

    for result in results:
        if not isinstance(result, ParticipantAnalysisResult):
            raise TypeError(
                "results must contain ParticipantAnalysisResult instances"
            )

        participant_id = result.participant_id

        if participant_id not in participant_ids:
            raise ValueError(
                f"Unknown participant ID: {participant_id}"
            )

        if participant_id in results_by_id:
            raise ValueError(
                f"Duplicate participant result: {participant_id}"
            )

        results_by_id[participant_id] = result

    # Initialize overall and condition-specific counters
    overall_counts = _empty_counts()
    condition_counts = {}
    participant_outcomes = []

    for condition in ParticipantCondition:
        condition_counts[condition] = _empty_counts()

    # Evaluate each participant in the cohort
    for participant in cohort.participants:
        participant_id = participant.participant_id
        condition = participant.condition

        result = results_by_id.get(participant_id)

        investigation_required = None
        recognition_rate = None
        decision_value = None

        if result is None:
            outcome = "missing"

        else:
            recognition = result.recognition
            decision = recognition.result

            investigation_required = recognition.investigation_required
            recognition_rate = recognition.recognition_rate

            # Determine the participant outcome
            if decision is RecognitionDecision.RECOGNISE:
                outcome = "recognise"

            elif decision is RecognitionDecision.NOT_RECOGNISE:
                outcome = "not_recognise"

            elif decision is RecognitionDecision.INCONCLUSIVE:
                outcome = "inconclusive"

            elif decision is None:
                outcome = "unresolved"

            else:
                raise ValueError(
                    f"Unsupported recognition decision: {decision!r}"
                )

            if decision is not None:
                decision_value = decision.value

        # Update both overall and condition-specific counters
        for counts in (overall_counts, condition_counts[condition]):
            counts["total"] += 1
            counts[outcome] += 1

            if investigation_required is True:
                counts["investigation_required"] += 1

        # Store individual participant outcomes
        participant_outcomes.append({
            "participant_id": participant_id,
            "condition": condition.value,
            "outcome": outcome,
            "decision": decision_value,
            "recognition_rate": recognition_rate,
            "investigation_required": investigation_required,
        })

    # Generate a summary for each participant condition
    by_condition = {}

    for condition, counts in condition_counts.items():
        by_condition[condition.value] = _summarize_counts(counts)

    # Build the final study report
    return {
        "schema_version": 1,
        "cohort_seed": int(cohort.seed),
        "overall": _summarize_counts(overall_counts),
        "by_condition": by_condition,
        "binary_evaluation": _calculate_binary_metrics(condition_counts),
        "participant_outcomes": participant_outcomes,
    }