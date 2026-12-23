"""Tests for the shared source contract and synthetic adapter."""

import inspect
import json

import numpy as np
import pytest

from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, DataSource, EventLabel, Recording, StimulusEvent
from imprint.data.synthetic import SyntheticDataSource
from imprint.evaluation.ground_truth import (
    ParticipantCondition,
    assign_participant_conditions,
    ground_truth_for_recording,
)


class DummySource(DataSource):
    def _load(self) -> Recording:
        return Recording(
            np.zeros((1, 4)),
            4,
            (ChannelInfo("Fz", ChannelRole.BRAIN),),
            metadata={"source_id": "dummy"},
        )


class InvalidDummySource(DataSource):
    def _load(self):
        return np.zeros((1, 4))


def test_concrete_source_implements_contract_and_returns_shared_recording():
    recording = DummySource().load()
    assert isinstance(recording, Recording)
    assert recording.n_channels == 1


def test_source_boundary_rejects_invalid_return_type():
    with pytest.raises(TypeError, match="must return Recording"):
        InvalidDummySource().load()


def test_source_contract_has_no_dataset_or_synthetic_dependencies():
    import imprint.core.interfaces as interfaces

    source = inspect.getsource(interfaces)
    assert "synthetic" not in source.lower()
    assert "erp" not in source.lower()
    assert "openbci" not in source.lower()


def test_synthetic_source_loads_configured_recording():
    config = load_config(overrides={"synthetic": {"duration_s": 2.0}})
    recording = SyntheticDataSource(config).load()

    assert isinstance(recording, Recording)
    assert recording.data.shape == (config.signal.brain_channel_count + config.signal.eye_channel_count, 500)
    assert recording.sampling_rate_hz == config.signal.sampling_rate
    assert recording.duration_s == pytest.approx(2.0)
    assert recording.signal_unit == "V"
    assert recording.channel_names[:6] == config.signal.brain_channels
    assert all(ch.role is ChannelRole.BRAIN for ch in recording.channels[:6])
    assert all(ch.role is ChannelRole.EYE for ch in recording.channels[6:])
    assert recording.events == ()
    assert "condition" not in recording.metadata


def test_synthetic_source_reproducibility_and_configured_shape():
    config = load_config(overrides={
        "signal": {"sampling_rate": 200.0},
        "synthetic": {"duration_s": 1.5},
    })
    left = SyntheticDataSource(config).load()
    right = SyntheticDataSource(config).load()

    assert left.data.shape == (8, 300)
    np.testing.assert_array_equal(left.data, right.data)


def test_participant_streams_are_repeatable_order_independent_and_distinct():
    config = load_config(overrides={"synthetic": {"duration_s": 2.0}})
    a_first = SyntheticDataSource(config, participant_id="P-A").load().data.copy()
    b_first = SyntheticDataSource(config, participant_id="P-B").load().data.copy()
    b_second = SyntheticDataSource(config, participant_id="P-B").load().data.copy()
    a_second = SyntheticDataSource(config, participant_id="P-A").load().data.copy()
    np.testing.assert_array_equal(a_first, a_second)
    np.testing.assert_array_equal(b_first, b_second)
    assert not np.array_equal(a_first, b_first)


def test_synthetic_source_persists_seed_rng_and_effective_config_provenance():
    config = load_config(overrides={"synthetic": {"duration_s": 2.0}})
    recording = SyntheticDataSource(config, participant_id="P001", seed=91).load()
    metadata = recording.metadata
    assert metadata["seed"] == 91
    assert metadata["rng_strategy"] == "sha256-participant-key/seedsequence-v1"
    streams = json.loads(metadata["rng_streams_json"])
    assert streams["root_seed"] == 91
    assert set(streams["streams"]) == {
        "brain_noise", "alpha", "line_noise", "drift", "events", "p300", "recognition",
        "eye_signals",
    }
    effective = json.loads(metadata["effective_config_json"])
    assert effective["synthetic"]["seed"] == 91
    assert effective["reproducibility"]["default_seed"] == 91
    assert len(metadata["effective_config_sha256"]) == 64


def test_synthetic_source_rejects_invalid_seed_override():
    with pytest.raises(ValueError, match="seed"):
        SyntheticDataSource(seed=True)


def test_synthetic_source_extends_duration_to_fit_supplied_event():
    from imprint.core import EventLabel, StimulusEvent

    config = load_config(overrides={"synthetic": {"duration_s": 1.0}})
    event = StimulusEvent("P01", "T01", "B01", EventLabel.PROBE, 1.0, 250)
    recording = SyntheticDataSource(config, events=(event,)).load()
    assert recording.events == (event,)
    assert recording.n_samples > event.sample_index
    assert recording.duration_s >= event.onset_time_s + config.session.picture_duration_ms / 1000


def test_ground_truth_is_evaluation_only_and_joined_by_opaque_participant_id():
    conditions = tuple(ParticipantCondition)
    assert len(conditions) == len({condition.value for condition in conditions}) == 5
    participant_ids = tuple(f"P{index:03d}" for index in range(len(conditions)))
    cohort = assign_participant_conditions(
        participant_ids,
        {condition: 1 for condition in conditions},
        seed=17,
    )
    from imprint.evaluation.ground_truth import ParticipantCohort
    cohort = ParticipantCohort.from_dict(cohort.to_dict())

    recordings = {
        participant_id: SyntheticDataSource(
            load_config(overrides={"synthetic": {"duration_s": 2.0}}),
            participant_id=participant_id,
            events=(StimulusEvent(
                participant_id,
                f"{participant_id}-trial-1",
                f"{participant_id}-block-1",
                EventLabel.PROBE,
                0.5,
                125,
            ),),
        ).load()
        for participant_id in participant_ids
    }

    assert {
        ground_truth_for_recording(recordings[person.participant_id], cohort)
        for person in cohort.participants
    } == set(conditions)
    for recording in recordings.values():
        assert set(recording.__dict__) == {
            "data", "sampling_rate_hz", "channels", "events", "metadata"
        }
        assert "condition" not in recording.metadata
        assert "ground_truth" not in recording.metadata
        assert all(
            value not in recording.metadata.values()
            for value in {condition.value for condition in conditions}
        )
        assert recording.events[0].label is EventLabel.PROBE
        assert not hasattr(recording.events[0], "condition")


def test_ground_truth_join_rejects_unknown_recording_id():
    from imprint.evaluation.ground_truth import Participant, ParticipantCohort

    cohort = ParticipantCohort(
        (Participant("P001", ParticipantCondition.INNOCENT),), seed=1
    )
    recording = SyntheticDataSource(participant_id="P002").load()
    with pytest.raises(KeyError, match="No ground truth"):
        ground_truth_for_recording(recording, cohort)


def test_source_boundary_only_returns_observable_recording():
    import inspect
    from imprint.data.synthetic.schedule import generate_event_schedule

    signature = inspect.signature(SyntheticDataSource)
    assert "condition" not in signature.parameters
    assert "ground_truth" not in signature.parameters
    assert "participant_id" in inspect.signature(generate_event_schedule).parameters
    assert "participant" not in inspect.signature(generate_event_schedule).parameters
    recording = SyntheticDataSource(participant_id="P001").load()
    assert isinstance(recording, Recording)
    assert not hasattr(recording, "condition")
    assert not hasattr(recording, "ground_truth")


@pytest.mark.parametrize("condition_label", [condition.value for condition in ParticipantCondition])
@pytest.mark.parametrize("identifier_field", ["participant_id", "recording_id"])
def test_synthetic_source_rejects_condition_coded_identifiers(
    condition_label, identifier_field
):
    with pytest.raises(ValueError, match="must not encode"):
        SyntheticDataSource(**{identifier_field: f"P001-{condition_label}"})


def test_production_contract_and_synthetic_path_do_not_import_truth_types():
    import inspect
    import imprint.core.interfaces as interfaces
    import imprint.core.recording as recording_model
    import imprint.data.synthetic.generator as generator
    import imprint.data.synthetic.schedule as schedule
    import imprint.data.synthetic.source as source

    for module in (interfaces, recording_model, generator, schedule, source):
        source_text = inspect.getsource(module)
        assert "evaluation.ground_truth" not in source_text
        assert "ParticipantCondition" not in source_text
        assert "ParticipantCohort" not in source_text


def test_old_randomness_imports_use_the_core_file():
    from imprint.core import randomness as core_randomness
    from imprint.data.synthetic import participant_rng
    from imprint.data.synthetic import randomness as old_randomness
    from imprint.data.synthetic.randomness import RNGPlan, validate_seed

    assert old_randomness is core_randomness
    assert participant_rng is core_randomness.participant_rng
    assert RNGPlan is core_randomness.RNGPlan
    assert validate_seed is core_randomness.validate_seed
