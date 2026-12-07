"""Tests for study-level participant evaluation."""

import json

import pytest

from imprint.analysis.p300 import P300MeasurementSet

from imprint.analysis.results import (
    ParticipantAnalysisResult,
    RecognitionResult,
    RecognitionDecision,
)

from imprint.evaluation import (
    Participant,
    ParticipantCohort,
    ParticipantCondition,
    evaluate_study,
)


def _make_result(
    participant_id,
    decision,
    *,
    investigation_required=False,
):
    """Create a controlled participant analysis result."""

    return ParticipantAnalysisResult(
        participant_id=participant_id,
        p300_measurements=P300MeasurementSet(
            measurements=(),
            exclusions=(),
        ),
        recognition=RecognitionResult(
            result=decision,
            checks_dict={},
            investigation_required=investigation_required,
            recognition_rate=None,
            total_rounds=None,
            threshold=None,
        ),
    )


@pytest.fixture
def study_data():
    """Create a cohort covering all five conditions."""

    knowing = ParticipantCondition.KNOWING
    innocent = ParticipantCondition.INNOCENT

    recognise = RecognitionDecision.RECOGNISE
    not_recognise = RecognitionDecision.NOT_RECOGNISE
    inconclusive = RecognitionDecision.INCONCLUSIVE

    cohort = ParticipantCohort(
        participants=(
            Participant("P001", knowing),
            Participant("P002", knowing),
            Participant("P003", knowing),
            Participant("P004", knowing),
            Participant("P005", knowing),
            Participant("P006", knowing),

            Participant("P007", innocent),
            Participant("P008", innocent),
            Participant("P009", innocent),
            Participant("P010", innocent),
            Participant("P011", innocent),
            Participant("P012", innocent),

            Participant(
                "P013",
                ParticipantCondition.COUNTERMEASURES,
            ),
            Participant(
                "P014",
                ParticipantCondition.INATTENTIVE,
            ),
            Participant(
                "P015",
                ParticipantCondition.DELIBERATE_PROBE_BLINKERS,
            ),
        ),
        seed=42,
    )

    results = [
        _make_result("P001", recognise),
        _make_result("P002", recognise),
        _make_result("P003", not_recognise),
        _make_result("P004", inconclusive),
        _make_result("P005", None),

        # P006 intentionally missing.

        _make_result("P007", not_recognise),
        _make_result("P008", not_recognise),
        _make_result("P009", not_recognise),
        _make_result("P010", recognise),
        _make_result("P011", inconclusive),
        _make_result("P012", None),

        _make_result(
            "P013",
            recognise,
            investigation_required=True,
        ),
        _make_result("P014", inconclusive),
        _make_result("P015", None),
    ]

    return results, cohort


def test_study_overall_summary(study_data):
    results, cohort = study_data

    report = evaluate_study(results, cohort)

    overall = report["overall"]

    assert report["schema_version"] == 1
    assert report["cohort_seed"] == 42

    assert overall["total"] == 15
    assert overall["analysed"] == 14
    assert overall["conclusive"] == 8

    assert overall["recognise"] == 4
    assert overall["not_recognise"] == 4
    assert overall["inconclusive"] == 3
    assert overall["unresolved"] == 3
    assert overall["missing"] == 1

    assert overall["investigation_required"] == 1

    assert overall["analysis_coverage"] == pytest.approx(
        14 / 15
    )

    assert overall["conclusive_rate"] == pytest.approx(
        8 / 15
    )

    assert overall["investigation_rate"] == pytest.approx(
        1 / 14
    )


def test_study_condition_summaries(study_data):
    results, cohort = study_data

    report = evaluate_study(results, cohort)

    summaries = report["by_condition"]

    assert len(summaries) == 5

    knowing = summaries[
        ParticipantCondition.KNOWING.value
    ]

    assert knowing["total"] == 6
    assert knowing["recognise"] == 2
    assert knowing["not_recognise"] == 1
    assert knowing["inconclusive"] == 1
    assert knowing["unresolved"] == 1
    assert knowing["missing"] == 1

    innocent = summaries[
        ParticipantCondition.INNOCENT.value
    ]

    assert innocent["total"] == 6
    assert innocent["recognise"] == 1
    assert innocent["not_recognise"] == 3
    assert innocent["inconclusive"] == 1
    assert innocent["unresolved"] == 1
    assert innocent["missing"] == 0

    countermeasures = summaries[
        ParticipantCondition.COUNTERMEASURES.value
    ]

    assert countermeasures["total"] == 1
    assert countermeasures["recognise"] == 1
    assert countermeasures["investigation_required"] == 1

    inattentive = summaries[
        ParticipantCondition.INATTENTIVE.value
    ]

    assert inattentive["inconclusive"] == 1

    blinkers = summaries[
        ParticipantCondition.DELIBERATE_PROBE_BLINKERS.value
    ]

    assert blinkers["unresolved"] == 1


def test_study_confusion_matrix(study_data):
    results, cohort = study_data

    report = evaluate_study(results, cohort)

    binary = report["binary_evaluation"]

    assert binary["confusion_matrix"] == {
        "tp": 2,
        "tn": 3,
        "fp": 1,
        "fn": 1,
    }

    assert binary["total_participants"] == 12
    assert binary["conclusive_participants"] == 7

    assert binary["inconclusive_participants"] == 2
    assert binary["unresolved_participants"] == 2
    assert binary["missing_participants"] == 1


def test_study_binary_metrics(study_data):
    results, cohort = study_data

    binary = evaluate_study(
        results, cohort
    )["binary_evaluation"]

    assert binary["accuracy"] == pytest.approx(5 / 7)

    assert binary["sensitivity"] == pytest.approx(2 / 3)

    assert binary["specificity"] == pytest.approx(3 / 4)

    assert binary["precision"] == pytest.approx(2 / 3)

    assert binary["f1_score"] == pytest.approx(2 / 3)

    assert binary["false_positive_rate"] == pytest.approx(
        1 / 4
    )

    assert binary["false_negative_rate"] == pytest.approx(
        1 / 3
    )

    assert binary["conclusive_coverage"] == pytest.approx(
        7 / 12
    )

    assert binary["inconclusive_rate"] == pytest.approx(
        2 / 12
    )

    assert binary["unresolved_rate"] == pytest.approx(
        2 / 12
    )

    assert binary["missing_rate"] == pytest.approx(
        1 / 12
    )


def test_study_confidence_intervals(study_data):
    results, cohort = study_data

    binary = evaluate_study(
        results, cohort
    )["binary_evaluation"]

    intervals = binary["confidence_intervals_95"]

    for metric in (
        "accuracy",
        "sensitivity",
        "specificity",
        "precision",
    ):
        interval = intervals[metric]

        assert 0.0 <= interval["lower"]
        assert interval["upper"] <= 1.0

        assert interval["lower"] <= binary[metric]
        assert binary[metric] <= interval["upper"]

    assert intervals["accuracy"]["lower"] == pytest.approx(
        0.3589344518
    )

    assert intervals["accuracy"]["upper"] == pytest.approx(
        0.9177810759
    )


def test_study_participant_outcomes(study_data):
    results, cohort = study_data

    report = evaluate_study(results, cohort)

    outcomes = {
        item["participant_id"]: item
        for item in report["participant_outcomes"]
    }

    assert len(outcomes) == 15

    assert outcomes["P001"]["outcome"] == "recognise"

    assert outcomes["P003"]["outcome"] == "not_recognise"

    assert outcomes["P004"]["outcome"] == "inconclusive"

    assert outcomes["P005"]["outcome"] == "unresolved"

    assert outcomes["P006"]["outcome"] == "missing"

    assert outcomes["P005"]["decision"] is None

    assert outcomes["P006"]["decision"] is None

    assert outcomes["P006"][
        "investigation_required"
    ] is None

    assert outcomes["P013"][
        "investigation_required"
    ] is True


def test_study_matches_results_by_participant_id(study_data):
    results, cohort = study_data

    original = evaluate_study(results, cohort)

    reversed_report = evaluate_study(
        reversed(results),
        cohort,
    )

    assert original == reversed_report


def test_study_rejects_duplicate_results(study_data):
    results, cohort = study_data

    duplicated = results + [results[0]]

    with pytest.raises(
        ValueError,
        match="Duplicate participant result",
    ):
        evaluate_study(duplicated, cohort)


def test_study_rejects_unknown_participant(study_data):
    results, cohort = study_data

    unknown = _make_result(
        "P999",
        RecognitionDecision.RECOGNISE,
    )

    with pytest.raises(
        ValueError,
        match="Unknown participant ID",
    ):
        evaluate_study(results + [unknown], cohort)


def test_study_rejects_invalid_result(study_data):
    _, cohort = study_data

    with pytest.raises(
        TypeError,
        match="ParticipantAnalysisResult",
    ):
        evaluate_study([None], cohort)


def test_study_rejects_invalid_cohort():
    with pytest.raises(
        TypeError,
        match="ParticipantCohort",
    ):
        evaluate_study([], None)


def test_study_with_all_results_missing(study_data):
    _, cohort = study_data

    report = evaluate_study([], cohort)

    overall = report["overall"]

    assert overall["total"] == 15
    assert overall["missing"] == 15
    assert overall["analysed"] == 0

    assert overall["analysis_coverage"] == 0.0
    assert overall["investigation_rate"] is None

    binary = report["binary_evaluation"]

    assert binary["missing_participants"] == 12

    assert binary["accuracy"] is None
    assert binary["sensitivity"] is None
    assert binary["specificity"] is None
    assert binary["precision"] is None
    assert binary["f1_score"] is None

    assert all(
        interval is None
        for interval in binary[
            "confidence_intervals_95"
        ].values()
    )


def test_study_without_binary_conditions():
    cohort = ParticipantCohort(
        participants=(
            Participant(
                "P001",
                ParticipantCondition.COUNTERMEASURES,
            ),
        ),
        seed=42,
    )

    results = [
        _make_result(
            "P001",
            RecognitionDecision.RECOGNISE,
            investigation_required=True,
        )
    ]

    report = evaluate_study(results, cohort)

    binary = report["binary_evaluation"]

    assert report["overall"]["total"] == 1

    assert binary["total_participants"] == 0
    assert binary["conclusive_participants"] == 0

    assert binary["accuracy"] is None
    assert binary["conclusive_coverage"] is None

    knowing = report["by_condition"][
        ParticipantCondition.KNOWING.value
    ]

    assert knowing["total"] == 0
    assert knowing["recognise_rate"] is None


def test_study_with_perfect_classification():
    cohort = ParticipantCohort(
        participants=(
            Participant(
                "P001",
                ParticipantCondition.KNOWING,
            ),
            Participant(
                "P002",
                ParticipantCondition.INNOCENT,
            ),
        ),
        seed=42,
    )

    results = [
        _make_result(
            "P001",
            RecognitionDecision.RECOGNISE,
        ),
        _make_result(
            "P002",
            RecognitionDecision.NOT_RECOGNISE,
        ),
    ]

    binary = evaluate_study(
        results,
        cohort,
    )["binary_evaluation"]

    assert binary["accuracy"] == 1.0
    assert binary["sensitivity"] == 1.0
    assert binary["specificity"] == 1.0
    assert binary["precision"] == 1.0
    assert binary["f1_score"] == 1.0

    assert binary["false_positive_rate"] == 0.0
    assert binary["false_negative_rate"] == 0.0

    assert binary["conclusive_coverage"] == 1.0


def test_study_report_is_json_serializable(study_data):
    results, cohort = study_data

    report = evaluate_study(results, cohort)

    restored = json.loads(
        json.dumps(report, allow_nan=False)
    )

    assert restored == report