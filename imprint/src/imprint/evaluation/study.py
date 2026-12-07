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


def _safe_ratio(
    numerator: int,
    denominator: int,
) -> float | None:
    """Return None when a metric is undefined."""

    if denominator == 0:
        return None

    return numerator / denominator


def _wilson_interval(
    successes: int,
    total: int,
) -> dict | None:
    """Calculate a 95% Wilson confidence interval."""

    if total == 0:
        return None

    z = 1.959963984540054
    proportion = successes / total

    denominator = 1 + z**2 / total

    center = (
        proportion + z**2 / (2 * total)
    ) / denominator

    margin = (
        z
        * sqrt(
            proportion * (1 - proportion) / total
            + z**2 / (4 * total**2)
        )
        / denominator
    )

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
    """Add outcome rates with explicit denominators."""

    total = counts["total"]

    analysed = total - counts["missing"]

    conclusive = (
        counts["recognise"]
        + counts["not_recognise"]
    )

    return {
        **counts,
        "analysed": analysed,
        "conclusive": conclusive,
        "analysis_coverage": _safe_ratio(
            analysed, total
        ),
        "conclusive_rate": _safe_ratio(
            conclusive, total
        ),
        "recognise_rate": _safe_ratio(
            counts["recognise"], total
        ),
        "not_recognise_rate": _safe_ratio(
            counts["not_recognise"], total
        ),
        "inconclusive_rate": _safe_ratio(
            counts["inconclusive"], total
        ),
        "unresolved_rate": _safe_ratio(
            counts["unresolved"], total
        ),
        "missing_rate": _safe_ratio(
            counts["missing"], total
        ),
        "investigation_rate": _safe_ratio(
            counts["investigation_required"],
            analysed,
        ),
    }


def evaluate_study(
    results: Iterable[ParticipantAnalysisResult],
    cohort: ParticipantCohort,
) -> dict:
    """Compare participant outcomes with evaluation-only truth.

    Binary metrics are restricted to KNOWING and INNOCENT
    participants with conclusive recognition decisions.

    Other conditions are reported descriptively.
    """

    if not isinstance(cohort, ParticipantCohort):
        raise TypeError(
            "cohort must be a ParticipantCohort instance"
        )

    truth_by_id = {
        participant.participant_id: participant.condition
        for participant in cohort.participants
    }

    results_by_id = {}

    for result in results:

        if not isinstance(
            result, ParticipantAnalysisResult
        ):
            raise TypeError(
                "results must contain "
                "ParticipantAnalysisResult instances"
            )

        participant_id = result.participant_id

        if participant_id not in truth_by_id:
            raise ValueError(
                f"Unknown participant ID: {participant_id}"
            )

        if participant_id in results_by_id:
            raise ValueError(
                f"Duplicate participant result: "
                f"{participant_id}"
            )

        results_by_id[participant_id] = result

    overall_counts = _empty_counts()

    condition_counts = {
        condition: _empty_counts()
        for condition in ParticipantCondition
    }

    participant_outcomes = []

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

            investigation_required = (
                recognition.investigation_required
            )

            recognition_rate = recognition.recognition_rate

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
                    f"Unsupported recognition decision: "
                    f"{decision!r}"
                )

            if decision is not None:
                decision_value = decision.value

        for counts in (
            overall_counts,
            condition_counts[condition],
        ):
            counts["total"] += 1
            counts[outcome] += 1

            if investigation_required is True:
                counts["investigation_required"] += 1

        participant_outcomes.append({
            "participant_id": participant_id,
            "condition": condition.value,
            "outcome": outcome,
            "decision": decision_value,
            "recognition_rate": recognition_rate,
            "investigation_required": (
                investigation_required
            ),
        })

    knowing = condition_counts[
        ParticipantCondition.KNOWING
    ]

    innocent = condition_counts[
        ParticipantCondition.INNOCENT
    ]

    tp = knowing["recognise"]
    fn = knowing["not_recognise"]

    tn = innocent["not_recognise"]
    fp = innocent["recognise"]

    binary_total = knowing["total"] + innocent["total"]

    conclusive_total = tp + tn + fp + fn

    binary_inconclusive = (
        knowing["inconclusive"]
        + innocent["inconclusive"]
    )

    binary_unresolved = (
        knowing["unresolved"]
        + innocent["unresolved"]
    )

    binary_missing = (
        knowing["missing"]
        + innocent["missing"]
    )

    binary_metrics = {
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

        "accuracy": _safe_ratio(
            tp + tn, conclusive_total
        ),

        "sensitivity": _safe_ratio(
            tp, tp + fn
        ),

        "specificity": _safe_ratio(
            tn, tn + fp
        ),

        "precision": _safe_ratio(
            tp, tp + fp
        ),

        "f1_score": _safe_ratio(
            2 * tp, 2 * tp + fp + fn
        ),

        "false_positive_rate": _safe_ratio(
            fp, fp + tn
        ),

        "false_negative_rate": _safe_ratio(
            fn, fn + tp
        ),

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

        "confidence_intervals_95": {
            "accuracy": _wilson_interval(
                tp + tn, conclusive_total
            ),
            "sensitivity": _wilson_interval(
                tp, tp + fn
            ),
            "specificity": _wilson_interval(
                tn, tn + fp
            ),
            "precision": _wilson_interval(
                tp, tp + fp
            ),
        },
    }

    return {
        "schema_version": 1,

        "cohort_seed": int(cohort.seed),

        "overall": _summarize_counts(
            overall_counts
        ),

        "by_condition": {
            condition.value: _summarize_counts(counts)
            for condition, counts
            in condition_counts.items()
        },

        "binary_evaluation": binary_metrics,

        "participant_outcomes": participant_outcomes,
    }