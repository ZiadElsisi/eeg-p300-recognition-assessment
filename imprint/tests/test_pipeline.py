import numpy as np
import pytest

from imprint.config import load_config
from imprint.core import EventLabel, StimulusEvent
from imprint.data.synthetic import (
    P300ResponseProfile,
    SyntheticDataSource,
)
from imprint.core.recording import (
    Recording,
    ChannelInfo,
    ChannelRole,
)
from imprint.analysis.pipeline import ParticipantAnalysisPipeline
from imprint.analysis.bootstrap import evaluate_bootstrap
from imprint.analysis.results import RecognitionDecision
from imprint.analysis.results import ParticipantAnalysisResult
from imprint.analysis.p300 import (
    P300Measurement,
    P300MeasurementSet,
    P300Exclusion,
)
from imprint.analysis.blink import (
    BlinkRatioResult,
    CategoryBlinkRatio,
)

from imprint.analysis.blink_countermeasure import (
    BlinkCountermeasureStatus,
)
from dataclasses import replace


def _make_blink_ratio_result(
    probe_count=10,
    irrelevant_count=20,
    target_count=10,
):
    """Build a synthetic no-blink summary for recognition unit tests."""
    categories = tuple(
        CategoryBlinkRatio(
            category=label,
            blink_positive_epochs=0,
            blink_negative_epochs=count,
            unusable_epochs=0,
            eligible_epochs=count,
            blink_proportion=0.0 if count else None,
        )
        for label, count in (
            (EventLabel.PROBE, probe_count),
            (EventLabel.IRRELEVANCE, irrelevant_count),
            (EventLabel.TARGET, target_count),
        )
    )

    difference = 0.0 if probe_count and irrelevant_count else None

    return BlinkRatioResult(
        event_results=(),
        categories=categories,
        probe_minus_irrelevance_difference=difference,
        absolute_probe_irrelevance_difference=difference,
        threshold_uv=100.0,
        ratio_difference_threshold=0.10,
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
        participant_id="P001",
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
        participant_id="P001",
    )
    assert result is None


def test_primary_bootstrap_missing_irrelevant_epochs():
    config = load_config()
    pipeline = ParticipantAnalysisPipeline(config)

    result = pipeline.run_primary_bootstrap(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[],
        participant_id="P001",
    )

    assert result is None


def test_attention_check_passes():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [12e-6] * 10,
        [2e-6] * 20,
        participant_id="P001",
    )

    assert result.passed is True
    assert result.measured_value == 1.0


def test_attention_check_fails():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [2e-6] * 10,
        [12e-6] * 20,
        participant_id="P001",
    )

    assert result.passed is False
    assert result.measured_value == 0.0


def test_attention_check_missing_target():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [],
        [2e-6] * 20,
        participant_id="P001",
    )

    assert result.passed is False
    assert result.measured_value is None


def test_attention_check_missing_irrelevant():
    pipeline = ParticipantAnalysisPipeline(load_config())

    result = pipeline.run_attention_check(
        [12e-6] * 10,
        [],
        participant_id="P001",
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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
    )

    assert result.result == RecognitionDecision.RECOGNISE
    assert result.recognition_rate == 1.0
    assert result.investigation_required is False
    assert result.blink_countermeasure_result is not None
    assert (
        result.blink_countermeasure_result.status
        is BlinkCountermeasureStatus.NOT_TRIGGERED
    )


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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(probe_count=5),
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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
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
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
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


def test_prepare_amplitudes_groups_by_category_and_stimulus():
    pipeline = ParticipantAnalysisPipeline(load_config())

    measurement_specs = [
        (EventLabel.PROBE, "stimulus-0001", 10e-6),
        (EventLabel.TARGET, "stimulus-0002", 12e-6),
        (EventLabel.IRRELEVANCE, "stimulus-0003", 2e-6),
        (EventLabel.IRRELEVANCE, "stimulus-0003", 3e-6),
        (EventLabel.IRRELEVANCE, "stimulus-0004", 4e-6),
    ]

    measurements = tuple(
        P300Measurement(
            participant_id="P001",
            trial_id=f"trial-{index + 1:03d}",
            stimulus_id=stimulus_id,
            block_id="block-001",
            event_type=label,
            event_sample_index=500 * (index + 1),
            epoch_index=index,
            channel="Pz",
            window_start_s=0.3,
            window_end_s=0.6,
            sample_count=75,
            p300_amplitude_v=amplitude,
        )
        for index, (label, stimulus_id, amplitude)
        in enumerate(measurement_specs)
    )

    measurement_set = P300MeasurementSet(
        measurements=measurements,
        exclusions=(),
    )

    probe, target, irrelevant, irrelevant_dict = (
        pipeline.prepare_amplitudes(measurement_set)
    )

    assert probe == [10e-6]
    assert target == [12e-6]
    assert irrelevant == [2e-6, 3e-6, 4e-6]

    assert irrelevant_dict == {
        "stimulus-0003": [2e-6, 3e-6],
        "stimulus-0004": [4e-6],
    }


def test_prepare_amplitudes_with_empty_measurements():
    pipeline = ParticipantAnalysisPipeline(load_config())

    measurement_set = P300MeasurementSet(
        measurements=(),
        exclusions=(),
    )

    probe, target, irrelevant, irrelevant_dict = (
        pipeline.prepare_amplitudes(measurement_set)
    )

    assert probe == []
    assert target == []
    assert irrelevant == []
    assert irrelevant_dict == {}


def test_prepare_amplitudes_ignores_exclusions():
    pipeline = ParticipantAnalysisPipeline(load_config())

    measurement = P300Measurement(
        participant_id="P001",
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

    exclusion = P300Exclusion(
        participant_id="P001",
        trial_id="trial-002",
        stimulus_id="stimulus-0002",
        block_id="block-001",
        event_type=EventLabel.IRRELEVANCE,
        event_sample_index=1000,
        epoch_index=1,
        reason="Invalid epoch",
    )

    measurement_set = P300MeasurementSet(
        measurements=(measurement,),
        exclusions=(exclusion,),
    )

    probe, target, irrelevant, irrelevant_dict = (
        pipeline.prepare_amplitudes(measurement_set)
    )

    assert probe == [10e-6]
    assert target == []
    assert irrelevant == []
    assert irrelevant_dict == {}


def test_participant_rng_is_reproducible():
    pipeline = ParticipantAnalysisPipeline(load_config())

    rng1 = pipeline._create_participant_rng(
        "P001", "recognition"
    )

    rng2 = pipeline._create_participant_rng(
        "P001", "recognition"
    )

    np.testing.assert_array_equal(
        rng1.random(10),
        rng2.random(10),
    )


def test_participant_rng_isolated_between_participants():
    pipeline = ParticipantAnalysisPipeline(load_config())

    rng1 = pipeline._create_participant_rng(
        "P001", "recognition"
    )

    rng2 = pipeline._create_participant_rng(
        "P002", "recognition"
    )

    assert not np.array_equal(
        rng1.random(10),
        rng2.random(10),
    )


def test_participant_rng_isolated_between_streams():
    pipeline = ParticipantAnalysisPipeline(load_config())

    rng1 = pipeline._create_participant_rng(
        "P001", "recognition"
    )

    rng2 = pipeline._create_participant_rng(
        "P001", "attention"
    )

    assert not np.array_equal(
        rng1.random(10),
        rng2.random(10),
    )


def test_participant_rng_is_order_independent():
    pipeline = ParticipantAnalysisPipeline(load_config())

    first = pipeline._create_participant_rng(
        "P001", "recognition"
    ).random(10)

    pipeline._create_participant_rng(
        "P002", "recognition"
    ).random(10)

    second = pipeline._create_participant_rng(
        "P001", "recognition"
    ).random(10)

    np.testing.assert_array_equal(first, second)


def test_primary_bootstrap_is_reproducible_per_participant():
    pipeline = ParticipantAnalysisPipeline(load_config())

    probe = [value * 1e-6 for value in range(1, 11)]
    irrelevant = [value * 1e-6 for value in range(1, 21)]

    first = pipeline.run_primary_bootstrap(
        probe,
        irrelevant,
        participant_id="P001",
    )

    other = pipeline.run_primary_bootstrap(
        probe,
        irrelevant,
        participant_id="P002",
    )

    second = pipeline.run_primary_bootstrap(
        probe,
        irrelevant,
        participant_id="P001",
    )

    assert first is not None
    assert other is not None
    assert second is not None

    assert first == second
    assert first.rounds != other.rounds


def test_recognition_is_reproducible_per_participant():
    pipeline = ParticipantAnalysisPipeline(load_config())

    probe = [value * 1e-6 for value in range(5, 15)]

    irrelevant_dict = {
        "stimulus-0001": [
            value * 1e-6 for value in range(1, 11)
        ],
        "stimulus-0002": [
            value * 1e-6 for value in range(3, 13)
        ],
    }

    irrelevant = (
        irrelevant_dict["stimulus-0001"]
        + irrelevant_dict["stimulus-0002"]
    )

    target = [15e-6] * 10

    first = pipeline.run_recognition(
        probe,
        irrelevant,
        irrelevant_dict,
        target,
        recording_quality=True,
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
    )

    pipeline.run_recognition(
        probe,
        irrelevant,
        irrelevant_dict,
        target,
        recording_quality=True,
        participant_id="P002",
        blink_ratio_result=_make_blink_ratio_result(),
    )

    second = pipeline.run_recognition(
        probe,
        irrelevant,
        irrelevant_dict,
        target,
        recording_quality=True,
        participant_id="P001",
        blink_ratio_result=_make_blink_ratio_result(),
    )

    assert first == second

@pytest.mark.parametrize(
    "case, expected_status, expected_decision",
    [
        (
            "detected",
            BlinkCountermeasureStatus.INCONCLUSIVE,
            RecognitionDecision.INCONCLUSIVE,
        ),
        (
            "unresolved",
            BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED,
            None,
        ),
        (
            "insufficient",
            BlinkCountermeasureStatus.INSUFFICIENT_DATA,
            None,
        ),
    ],
)
def test_recognition_blink_countermeasure_gate(
    case,
    expected_status,
    expected_decision,
):
    overrides = {}

    if case == "detected":
        overrides = {
            "blink_correction": {
                "fisher_significance_level": 0.05,
                "fisher_test_alternative": "greater",
            }
        }

    pipeline = ParticipantAnalysisPipeline(
        load_config(overrides=overrides)
    )

    blink_result = _make_blink_ratio_result()

    probe, irrelevant, target = blink_result.categories

    if case == "insufficient":
        probe = replace(
            probe,
            blink_positive_epochs=0,
            blink_negative_epochs=0,
            unusable_epochs=10,
            eligible_epochs=0,
            blink_proportion=None,
        )

        difference = None

    else:
        probe = replace(
            probe,
            blink_positive_epochs=10,
            blink_negative_epochs=0,
            blink_proportion=1.0,
        )

        difference = 1.0

    blink_result = replace(
        blink_result,
        categories=(probe, irrelevant, target),
        probe_minus_irrelevance_difference=difference,
        absolute_probe_irrelevance_difference=difference,
    )

    result = pipeline.run_recognition(
        probe_amplitudes=[10e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 20,
        irrelevant_dict={
            "image_1": [2e-6] * 10,
            "image_2": [2e-6] * 10,
        },
        target_amplitudes=[12e-6] * 10,
        recording_quality=True,
        participant_id="P001",
        blink_ratio_result=blink_result,
    )

    assert result.result is expected_decision
    assert result.recognition_rate is None
    assert result.total_rounds is None
    assert result.blink_countermeasure_result is not None

    assert (
        result.blink_countermeasure_result.status
        is expected_status
    )
@pytest.mark.parametrize(
    "artifact_indices",
    [
        (),
        (1,),
        (0, 1, 2),
    ],
    ids=[
        "clean_recording",
        "partial_rejection",
        "all_rejected",
    ],
)
def test_pipeline_artifact_rejection(artifact_indices):
    config = load_config(
        overrides={
            "filtering": {
                "filter_order": 4,
            },
            "artifact_rejection": {
                "peak_to_peak_threshold_uv": 150.0,
                "apply_to_brain_channels": True,
                "inconclusive_on_poor_recording": True,
            },
        }
    )

    sampling_rate = 250.0

    data = np.zeros((1, 3000))

    events = tuple(
        StimulusEvent(
            participant_id="P001",
            trial_id=f"trial-{index + 1:03d}",
            stimulus_id=f"stimulus-{index + 1:04d}",
            block_id="block-001",
            label=label,
            onset_time_s=onset,
            sample_index=int(onset * sampling_rate),
        )
        for index, (label, onset) in enumerate(
            (
                (EventLabel.PROBE, 2.0),
                (EventLabel.IRRELEVANCE, 5.0),
                (EventLabel.TARGET, 8.0),
            )
        )
    )

    # Inject large artifacts into selected epochs.
    for index in artifact_indices:
        start = events[index].sample_index + 25

        times = np.arange(100) / sampling_rate

        data[0, start:start + 100] = (
            500e-6 * np.sin(2 * np.pi * 10 * times)
        )

    recording = Recording(
        data=data,
        sampling_rate_hz=sampling_rate,
        channels=(
            ChannelInfo(
                name="Pz",
                role=ChannelRole.BRAIN,
            ),
        ),
        events=events,
        metadata={"participant_id": "P001"},
    )

    pipeline = ParticipantAnalysisPipeline(config)

    rejection = pipeline.preprocess(recording)

    expected_accepted = 3 - len(artifact_indices)

    assert rejection.total_epochs == 3
    assert rejection.accepted_count == expected_accepted
    assert rejection.rejected_count == len(artifact_indices)

    assert rejection.rejected_fraction == pytest.approx(
        len(artifact_indices) / 3
    )

    assert rejection.poor_recording == (
        expected_accepted == 0
    )

    assert rejection.inconclusive_required == (
        expected_accepted == 0
    )

    # Verify rejected epoch identities.
    assert tuple(
        item.epoch_index for item in rejection.rejected
    ) == artifact_indices

    for item in rejection.rejected:
        assert item.event == events[item.epoch_index]
        assert item.peak_to_peak_uv > 150.0
        assert item.rejected_channels == ("Pz",)

    # Verify that only accepted epochs reach P300.
    measurements = pipeline.measure(recording)

    assert len(measurements.measurements) == expected_accepted
    assert len(measurements.exclusions) == 0

    expected_trial_ids = [
        event.trial_id
        for index, event in enumerate(events)
        if index not in artifact_indices
    ]

    assert [
        item.trial_id
        for item in measurements.measurements
    ] == expected_trial_ids
