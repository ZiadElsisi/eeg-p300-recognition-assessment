import numpy as np
import pytest

from imprint.config import load_config
from imprint.core import EventLabel, StimulusEvent
from imprint.data.synthetic import (
    P300ResponseProfile,
    SyntheticDataSource,
)
from imprint.analysis.pipeline import ParticipantAnalysisPipeline
from imprint.analysis.bootstrap import evaluate_bootstrap
from imprint.analysis.results import RecognitionDecision
from imprint.analysis.results import ParticipantAnalysisResult
import pytest
from imprint.analysis.p300 import (
    P300Measurement,
    P300MeasurementSet,
    P300Exclusion,
)

def test_pipeline_measures_synthetic_recording():
    config = load_config(
        overrides={
            "filtering": {
                "filter_order": 4,
            },
            "session": {
                "picture_duration_ms": 1500,
            },
        }
    )

    events = (
        StimulusEvent(
            participant_id="P001",
            trial_id="trial-001",
            block_id="block-001",
            label=EventLabel.PROBE,
            onset_time_s=2.0,
            sample_index=500,
        ),
        StimulusEvent(
            participant_id="P001",
            trial_id="trial-002",
            block_id="block-001",
            label=EventLabel.IRRELEVANCE,
            onset_time_s=5.0,
            sample_index=1250,
        ),
        StimulusEvent(
            participant_id="P001",
            trial_id="trial-003",
            block_id="block-001",
            label=EventLabel.TARGET,
            onset_time_s=8.0,
            sample_index=2000,
        ),
    )

    source = SyntheticDataSource(
        config,
        participant_id="P001",
        events=events,
        seed=42,
        p300_profile=P300ResponseProfile(
            10.0,
            2.0,
            12.0,
        ),
    )

    recording = source.load()

    pipeline = ParticipantAnalysisPipeline(config)
    result = pipeline.measure(recording)

    assert len(result.measurements) == 3
    assert len(result.exclusions) == 0

    for measurement in result.measurements:
        assert measurement.participant_id == "P001"
        assert np.isfinite(measurement.p300_amplitude_v)

    assert {
        measurement.event_type
        for measurement in result.measurements
    } == {
        EventLabel.PROBE,
        EventLabel.IRRELEVANCE,
        EventLabel.TARGET,
    }

def test_primary_bootstrap_with_valid_amplitudes():
    config = load_config()
    pipeline = ParticipantAnalysisPipeline(config)

    result = pipeline.run_primary_bootstrap(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
    )

    assert result is not None
    assert result.iterations == config.bootstrap.iterations
    assert result.sample_count_per_group == 10
    assert evaluate_bootstrap(result) == 1.0

def test_primary_bootstrap_insufficient_probe_epochs():
    config = load_config()
    pipeline = ParticipantAnalysisPipeline(config)

    result = pipeline.run_primary_bootstrap(
        probe_amplitudes=[10e-6] * 5,
        irrelevant_amplitudes=[2e-6] * 20,
    )
    assert result is None

def test_primary_bootstrap_missing_irrelevant_epochs():
    config = load_config()
    pipeline = ParticipantAnalysisPipeline(config)

    result = pipeline.run_primary_bootstrap(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[],
    )

    assert result is None

def test_attention_check_passes():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [12e-6] * 10,
        [2e-6] * 20,
    )

    assert result.passed is True
    assert result.measured_value == 1.0

def test_attention_check_fails():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [2e-6] * 10,
        [12e-6] * 20,
    )

    assert result.passed is False
    assert result.measured_value == 0.0

def test_attention_check_missing_target():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [],
        [2e-6] * 20,
    )

    assert result.passed is False
    assert result.measured_value is None

def test_attention_check_missing_irrelevant():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [12e-6] * 10,
        [],
    )

    assert result.passed is False
    assert result.measured_value is None

def test_recognition_positive():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=True,
    )

    assert result.result == RecognitionDecision.RECOGNISE
    assert result.recognition_rate == 1.0
    assert result.investigation_required is False


def test_recognition_negative():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_recognition(
        probe_amplitudes=[1e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=True,
    )

    assert result.result == RecognitionDecision.NOT_RECOGNISE
    assert result.recognition_rate == 0.0
    assert result.investigation_required is False


def test_recognition_inconclusive_failed_attention():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[1e-6] * 10,
        recording_quality=True,
    )

    assert result.result == RecognitionDecision.INCONCLUSIVE
    assert result.recognition_rate is None
    assert result.checks_dict["attention_check"].passed is False


def test_recognition_inconclusive_poor_recording_quality():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=False,
    )

    assert result.result == RecognitionDecision.INCONCLUSIVE
    assert result.recognition_rate is None
    assert result.checks_dict["recording_quality_check"].passed is False


def test_recognition_inconclusive_insufficient_probes():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 5,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=True,
    )

    assert result.result == RecognitionDecision.INCONCLUSIVE
    assert result.recognition_rate is None
    assert result.checks_dict["probe_count_check"].passed is False

def test_participant_analysis_result():
    from imprint.analysis.p300 import P300MeasurementSet

    pipeline = ParticipantAnalysisPipeline(load_config())

    recognition = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=True,
    )

    measurements = P300MeasurementSet(
        measurements=(),
        exclusions=(),
    )

    result = ParticipantAnalysisResult(
        participant_id="P001",
        p300_measurements=measurements,
        recognition=recognition,
    )

    assert result.participant_id == "P001"
    assert result.recognition is recognition
    assert result.p300_measurements is measurements
    assert result.valid_measurement_count == 0
    assert result.excluded_measurement_count == 0

def test_participant_result_rejects_mixed_participants():
    pipeline = ParticipantAnalysisPipeline(load_config())

    recognition = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=True,
    )

    measurement = P300Measurement(
        participant_id="P002",
        trial_id="trial-001",
        stimulus_id="stimulus-0001",
        block_id="block-001",
        event_type=EventLabel.PROBE,
        event_sample_index=500,
        epoch_index=0,
        channel="Pz",
        window_start_s=0.3,
        window_end_s=0.6,
        sample_count=75,
        p300_amplitude_v=10e-6,
    )

    measurements = P300MeasurementSet(
        measurements=(measurement,),
        exclusions=(),
    )

    with pytest.raises(
        ValueError,
        match="Measurement belongs to a different participant",
    ):
        ParticipantAnalysisResult(
            participant_id="P001",
            p300_measurements=measurements,
            recognition=recognition,
        )

def test_participant_result_rejects_mixed_exclusions():
    pipeline = ParticipantAnalysisPipeline(load_config())

    recognition = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=True,
    )

    exclusion = P300Exclusion(
        participant_id="P002",
        trial_id="trial-001",
        stimulus_id="stimulus-0001",
        block_id="block-001",
        event_type=EventLabel.PROBE,
        event_sample_index=500,
        epoch_index=0,
        reason="Invalid epoch",
    )

    measurements = P300MeasurementSet(
        measurements=(),
        exclusions=(exclusion,),
    )

    with pytest.raises(
        ValueError,
        match="Excluded epoch belongs to a different participant",
    ):
        ParticipantAnalysisResult(
            participant_id="P001",
            p300_measurements=measurements,
            recognition=recognition,
        )