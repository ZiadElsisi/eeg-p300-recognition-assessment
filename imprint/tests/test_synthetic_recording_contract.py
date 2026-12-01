"""Integrated public-contract tests for the synthetic Recording source."""

from collections import Counter

import numpy as np
import pytest

from imprint.config import load_config
from imprint.core import ChannelRole, EventLabel
from imprint.data.synthetic import SyntheticDataSource
from imprint.data.synthetic.schedule import generate_event_schedule
from imprint.evaluation.ground_truth import (
    ParticipantCondition,
    assign_participant_conditions,
    ground_truth_for_recording,
)


@pytest.fixture
def short_config():
    return load_config(overrides={"synthetic": {"duration_s": 8.0}})


def test_source_recording_dimensions_rate_and_named_channels(short_config):
    recording = SyntheticDataSource(short_config, seed=501).load()
    pz_index = recording.channel_names.index("Pz")

    assert recording.data.ndim == 2
    assert recording.data.shape == (8, 8 * 250)
    assert recording.data.shape[0] == len(recording.channel_names)
    assert recording.n_samples == int(recording.duration_s * recording.sampling_rate_hz)
    assert recording.sampling_rate_hz == short_config.signal.sampling_rate == 250.0
    assert recording.duration_s == pytest.approx(8.0)
    assert len(set(recording.channel_names)) == 8
    assert recording.channel_names == (
        "Fz", "Cz", "Pz", "P3", "P4", "Oz", "EYE_HORIZONTAL", "EYE_VERTICAL"
    )
    assert recording.channels[pz_index].role is ChannelRole.BRAIN
    assert all(channel.role is ChannelRole.BRAIN for channel in recording.channels[:6])
    assert all(channel.role is ChannelRole.EYE for channel in recording.channels[6:])
    assert recording.data.dtype == np.float64
    assert np.isfinite(recording.data).all()


def test_scheduled_events_keep_counts_timing_and_bounds_when_attached(short_config):
    participant_id = "P-EVENTS"
    events = generate_event_schedule(
        short_config,
        participant_id,
        n_probe=2,
        n_irrelevance=3,
        n_target=1,
        first_event_onset_s=0.5,
        inter_event_interval_s=0.5,
        trials_per_block=3,
        seed=502,
    )
    recording = SyntheticDataSource(
        short_config, participant_id=participant_id, events=tuple(events), seed=502
    ).load()

    assert recording.events == tuple(events)
    assert Counter(event.label for event in recording.events) == {
        EventLabel.PROBE: 2,
        EventLabel.IRRELEVANCE: 3,
        EventLabel.TARGET: 1,
    }
    assert [event.onset_time_s for event in recording.events] == sorted(
        event.onset_time_s for event in recording.events
    )
    assert [right.onset_time_s - left.onset_time_s for left, right in zip(
        recording.events, recording.events[1:]
    )] == pytest.approx([0.5] * (len(recording.events) - 1))
    for event in recording.events:
        assert event.participant_id == participant_id
        assert event.sample_index == round(event.onset_time_s * recording.sampling_rate_hz)
        assert 0 <= event.sample_index < recording.n_samples
        assert event.onset_time_s == pytest.approx(event.sample_index / recording.sampling_rate_hz)


def test_five_condition_cohort_replays_per_participant_without_truth_leak(short_config):
    participant_ids = tuple(f"P{index:02d}" for index in range(5))
    counts = {condition: 1 for condition in ParticipantCondition}
    cohort = assign_participant_conditions(participant_ids, counts, seed=503)
    repeated_cohort = assign_participant_conditions(participant_ids, counts, seed=503)
    assert {person.participant_id: person.condition for person in cohort.participants} == {
        person.participant_id: person.condition for person in repeated_cohort.participants
    }

    forward = {
        participant_id: SyntheticDataSource(
            short_config, participant_id=participant_id, seed=504
        ).load()
        for participant_id in participant_ids
    }
    reverse = {
        participant_id: SyntheticDataSource(
            short_config, participant_id=participant_id, seed=504
        ).load()
        for participant_id in reversed(participant_ids)
    }

    assert set(ground_truth_for_recording(recording, cohort) for recording in forward.values()) == set(
        ParticipantCondition
    )
    for participant_id in participant_ids:
        np.testing.assert_array_equal(forward[participant_id].data, reverse[participant_id].data)
        assert not hasattr(forward[participant_id], "condition")
        assert "condition" not in forward[participant_id].metadata
        assert "ground_truth" not in forward[participant_id].metadata
    for index, left in enumerate(participant_ids):
        for right in participant_ids[index + 1:]:
            assert not np.array_equal(forward[left].data, forward[right].data)


def test_source_recording_metadata_and_signal_are_validated_and_read_only(short_config):
    recording = SyntheticDataSource(
        short_config, participant_id="P-METADATA", seed=505
    ).load()

    assert recording.metadata["seed"] == 505
    assert recording.metadata["source_id"] == "synthetic"
    assert recording.metadata["effective_config_sha256"]
    assert not recording.data.flags.writeable
    with pytest.raises(ValueError):
        recording.data[0, 0] = 0.0
