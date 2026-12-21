"""Tests for participant report generation and JSON export."""

import json
from dataclasses import replace

import numpy as np
import pytest

from imprint.config import load_config

from imprint.core import (
    Recording,
    ChannelInfo,
    ChannelRole,
    EventLabel,
    StimulusEvent,
)

from imprint.analysis.pipeline import ParticipantAnalysisPipeline

from imprint.analysis.p300 import P300MeasurementSet

from imprint.analysis.results import (
    ParticipantAnalysisResult,
    RecognitionResult,
    RecognitionDecision,
)

from imprint.reporting import (
    generate_participant_report,
    save_participant_report,
)


@pytest.fixture(scope="module")
def analysis_result():
    """Generate a controlled participant analysis result."""

    config = load_config(
        overrides={
            "filtering": {
                "filter_order": 4,
            },
            "session": {
                "picture_duration_ms": 1500,
            },
            "bootstrap": {
                "iterations": 40,
            },
            "blink_correction": {
                "eog_blink_channel_names": ["EOG"],
            },
        }
    )

    sampling_rate = 250.0

    specs = (
        [(EventLabel.PROBE, "stimulus-0001")] * 10
        + [(EventLabel.IRRELEVANCE, "stimulus-0002")] * 10
        + [(EventLabel.IRRELEVANCE, "stimulus-0003")] * 10
        + [(EventLabel.TARGET, "stimulus-0004")] * 10
        + [(EventLabel.IRRELEVANCE, "stimulus-0002")]
    )

    amplitudes = {
        EventLabel.PROBE: 10e-6,
        EventLabel.IRRELEVANCE: 2e-6,
        EventLabel.TARGET: 12e-6,
    }

    data = np.zeros(
        (2, (len(specs) * 3 + 3) * 250)
    )

    times = np.arange(250) / sampling_rate

    events = []

    for index, (label, stimulus_id) in enumerate(specs):
        onset = 2.0 + index * 3.0

        start = int(onset * sampling_rate)

        events.append(
            StimulusEvent(
                participant_id="P001",
                trial_id=f"trial-{index + 1:03d}",
                stimulus_id=stimulus_id,
                block_id="block-001",
                label=label,
                onset_time_s=onset,
                sample_index=start,
            )
        )

        data[0, start:start + 250] = (
            amplitudes[label]
            * np.exp(
                -0.5 * ((times - 0.4) / 0.06) ** 2
            )
        )

        # Inject an artifact into the final epoch.
        if index == len(specs) - 1:
            data[0, start + 25:start + 125] += (
                500e-6 * np.sin(
                    2 * np.pi * 10
                    * np.arange(100) / sampling_rate
                )
            )

    recording = Recording(
        data=data,
        sampling_rate_hz=sampling_rate,
        channels=(
            ChannelInfo("Pz", ChannelRole.BRAIN),
            ChannelInfo("EOG", ChannelRole.EYE),
        ),
        events=tuple(events),
        metadata={
            "participant_id": "P001",
            "session_id": "session-001",
            "recording_id": "recording-001",
        },
    )

    pipeline = ParticipantAnalysisPipeline(config)

    return pipeline.analyze(
        recording,
        participant_id="P001",
        recording_quality=True,
    )


def test_generate_participant_report(analysis_result):
    report = generate_participant_report(analysis_result)

    assert report["schema_version"] == 1
    assert report["participant_id"] == "P001"

    assert report["recording_quality"] is True
    assert report["eog_regression_applied"] is None

    recognition = report["recognition"]

    assert recognition["decision"] == (
        RecognitionDecision.RECOGNISE.value
    )

    assert recognition["recognition_rate"] == 1.0
    assert recognition["total_rounds"] == 40

    assert recognition["threshold"] == (
        analysis_result.recognition.threshold
    )

    assert recognition["investigation_required"] is (
        analysis_result.recognition.investigation_required
    )

    assert recognition["checks"]["attention_check"][
        "passed"
    ] is True


def test_report_contains_p300_measurements(analysis_result):
    report = generate_participant_report(analysis_result)

    p300 = report["p300"]

    assert p300["signal_unit"] == "V"
    assert p300["valid_measurement_count"] == 40
    assert p300["excluded_measurement_count"] == 0

    assert len(p300["measurements"]) == 40
    assert p300["exclusions"] == []

    for measurement in p300["measurements"]:
        assert measurement["participant_id"] == "P001"
        assert measurement["channel"] == "Pz"

        assert np.isfinite(
            measurement["p300_amplitude_v"]
        )

    assert {
        item["event_type"]
        for item in p300["measurements"]
    } == {
        EventLabel.PROBE.value,
        EventLabel.IRRELEVANCE.value,
        EventLabel.TARGET.value,
    }


def test_report_contains_artifact_rejection(analysis_result):
    report = generate_participant_report(analysis_result)

    artifact = report["artifact_rejection"]

    assert artifact["total_epochs"] == 41
    assert artifact["accepted_count"] == 40
    assert artifact["rejected_count"] == 1

    assert artifact["rejected_fraction"] == pytest.approx(
        1 / 41
    )

    assert artifact["threshold_uv"] == 150.0
    assert artifact["poor_recording"] is False
    assert artifact["inconclusive_required"] is False

    rejected = artifact["rejected_epochs"]

    assert len(rejected) == 1

    assert rejected[0]["event"]["trial_id"] == "trial-041"

    assert rejected[0]["rejected_channels"] == ["Pz"]

    assert rejected[0]["peak_to_peak_uv"] > 150.0

    # Raw EEG arrays must not be exported.
    assert "accepted" not in artifact
    assert "data" not in artifact


@pytest.mark.skip(reason="Blink checks are switched off in the pipeline and recognition.")
def test_report_contains_blink_analysis(analysis_result):
    report = generate_participant_report(analysis_result)

    blink = report["blink_analysis"]

    assert blink is not None

    categories = {
        item["category"]: item
        for item in blink["categories"]
    }

    probe = categories[EventLabel.PROBE.value]
    irrelevant = categories[EventLabel.IRRELEVANCE.value]

    assert probe["eligible_epochs"] == 10
    assert irrelevant["eligible_epochs"] == 21

    assert probe["blink_proportion"] == 0.0
    assert irrelevant["blink_proportion"] == 0.0

    assert blink[
        "probe_minus_irrelevance_difference"
    ] == 0.0

    countermeasure = report["blink_countermeasure"]

    assert countermeasure is not None
    assert countermeasure["status"] == "not_triggered"


def test_report_preserves_unavailable_results():
    result = ParticipantAnalysisResult(
        participant_id="P001",
        p300_measurements=P300MeasurementSet(
            measurements=(),
            exclusions=(),
        ),
        recognition=RecognitionResult(
            result=None,
            checks_dict={
                "attention_check": None,
            },
            investigation_required=False,
            recognition_rate=None,
            total_rounds=None,
            threshold=None,
        ),
    )

    report = generate_participant_report(result)

    assert report["recording_quality"] is None
    assert report["eog_regression_applied"] is None

    assert report["recognition"]["decision"] is None
    assert report["recognition"]["recognition_rate"] is None

    assert report["recognition"]["checks"][
        "attention_check"
    ] is None

    assert report["artifact_rejection"] is None
    assert report["blink_analysis"] is None
    assert report["blink_countermeasure"] is None

    assert report["p300"]["valid_measurement_count"] == 0

    # Unavailable values must remain JSON null.
    restored = json.loads(
        json.dumps(report, allow_nan=False)
    )

    assert restored == report


def test_save_participant_report(
    analysis_result,
    tmp_path,
):
    output_path = (
        tmp_path
        / "participants"
        / "P001.json"
    )

    saved_path = save_participant_report(
        analysis_result,
        output_path,
    )

    assert saved_path == output_path
    assert saved_path.is_file()

    loaded_report = json.loads(
        saved_path.read_text(encoding="utf-8")
    )

    expected_report = generate_participant_report(
        analysis_result
    )

    assert loaded_report == expected_report


def test_report_rejects_invalid_input():
    with pytest.raises(
        TypeError,
        match="ParticipantAnalysisResult",
    ):
        generate_participant_report(None)


def test_report_export_rejects_non_finite_values(
    analysis_result,
    tmp_path,
):
    invalid_recognition = replace(
        analysis_result.recognition,
        recognition_rate=float("nan"),
    )

    invalid_result = replace(
        analysis_result,
        recognition=invalid_recognition,
    )

    output_path = tmp_path / "invalid.json"

    with pytest.raises(ValueError):
        save_participant_report(
            invalid_result,
            output_path,
        )

    assert not output_path.exists()

def test_pipeline_report_and_study_integration(
    analysis_result,
    tmp_path,
):
    from imprint.evaluation import (
        Participant,
        ParticipantCohort,
        ParticipantCondition,
        evaluate_study,
    )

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

    path = save_participant_report(
        analysis_result,
        tmp_path / "P001.json",
    )

    participant_report = json.loads(
        path.read_text(encoding="utf-8")
    )

    study_report = evaluate_study(
        [analysis_result],
        cohort,
    )

    binary = study_report["binary_evaluation"]

    assert participant_report["participant_id"] == "P001"

    assert participant_report["recognition"]["decision"] == (
        study_report["participant_outcomes"][0]["decision"]
    )

    assert binary["confusion_matrix"] == {
        "tp": 1,
        "tn": 0,
        "fp": 0,
        "fn": 0,
    }

    assert binary["accuracy"] == 1.0
    assert binary["specificity"] is None

    assert binary["conclusive_coverage"] == 0.5
    assert binary["missing_participants"] == 1

    assert "condition" not in participant_report
    assert "ground_truth" not in participant_report