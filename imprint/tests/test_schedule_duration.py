"""Schedule-derived recording length and complete-session integration tests."""

from math import ceil

import numpy as np
import pytest

from imprint.config import load_config
from imprint.core import EventLabel, StimulusEvent
from imprint.data.synthetic import SyntheticDataSource, generate_recording_data
from imprint.data.synthetic.p300_generation import response_support_duration_s
from imprint.data.synthetic.schedule import generate_event_schedule, required_recording_duration_s
from imprint.evaluation import assign_participant_conditions, generate_recordings_for_cohort
from imprint.evaluation.ground_truth import ParticipantCondition


def _event(participant_id: str, trial: str, onset_s: float, rate: float) -> StimulusEvent:
    return StimulusEvent(
        participant_id,
        f"{participant_id}-trial-{trial}",
        f"{participant_id}-block-0001",
        EventLabel.PROBE,
        onset_s,
        round(onset_s * rate),
    )


def test_explicit_duration_uses_ceil_and_configured_sampling_rate():
    config = load_config(overrides={"signal": {"sampling_rate": 333.0}})
    data = generate_recording_data(config, duration_s=0.0101)
    assert data.shape == (8, ceil(0.0101 * 333.0)) == (8, 4)
    assert data.dtype == np.float64


def test_event_schedule_controls_duration_and_standalone_default_remains():
    config = load_config(overrides={"synthetic": {"duration_s": 10.0}})
    short_events = (_event("P-SHORT", "0001", 1.0, config.signal.sampling_rate),)
    long_events = (_event("P-LONG", "0001", 5.0, config.signal.sampling_rate),)
    short = SyntheticDataSource(config, events=short_events).load()
    long = SyntheticDataSource(config, events=long_events).load()
    standalone = SyntheticDataSource(config).load()

    assert short.duration_s >= 1.0 + config.session.picture_duration_ms / 1000
    assert long.duration_s >= 5.0 + config.session.picture_duration_ms / 1000
    assert long.duration_s > short.duration_s
    assert short.n_samples == ceil(short.duration_s * config.signal.sampling_rate)
    assert standalone.duration_s == config.synthetic.duration_realized_s == 10.0


def test_schedule_duration_uses_real_last_onset_and_not_approximate_minutes():
    config = load_config()
    events = tuple(
        _event("P-TIMING", f"{index:04d}", onset, config.signal.sampling_rate)
        for index, onset in enumerate((1.0, 2.25, 4.5), start=1)
    )
    duration = required_recording_duration_s(events, config)
    recording = SyntheticDataSource(config, events=events).load()

    final_margin_s = max(
        config.session.picture_duration_ms / 1000, config.epoching.epoch_end_seconds
    )
    assert duration == pytest.approx(4.5 + final_margin_s)
    assert recording.duration_s == ceil(duration * config.signal.sampling_rate) / config.signal.sampling_rate
    assert recording.duration_s != config.session.approximate_stimulus_duration_minutes * 60


def test_full_480_event_experiment_fits_picture_and_p300_windows():
    config = load_config()
    cohort = assign_participant_conditions(
        ["P-FULL"], {condition: int(condition is ParticipantCondition.KNOWING) for condition in ParticipantCondition},
        seed=809,
    )
    recording = generate_recordings_for_cohort(config, cohort, seed=810)["P-FULL"]
    replay = generate_recordings_for_cohort(config, cohort, seed=810)["P-FULL"]
    picture_s = config.session.picture_duration_ms / 1000
    p300_s = response_support_duration_s(config.synthetic_p300)

    assert len(recording.events) == config.session.total_trials == 480
    assert recording.n_channels == config.signal.brain_channel_count + config.signal.eye_channel_count
    assert replay.events == recording.events
    np.testing.assert_array_equal(replay.data, recording.data)
    assert recording.n_samples == ceil(
        required_recording_duration_s(recording.events, config, include_p300=True)
        * config.signal.sampling_rate
    )
    for event in recording.events:
        assert event.sample_index == round(event.onset_time_s * recording.sampling_rate_hz)
        assert 0 <= event.sample_index < recording.n_samples
        assert event.onset_time_s + picture_s <= recording.duration_s
        assert event.sample_index / recording.sampling_rate_hz + p300_s <= recording.duration_s
    assert recording.duration_s < config.session.approximate_stimulus_duration_minutes * 60 + 60


def test_session_schedule_replays_independently_of_signal_generation_order():
    config = load_config()
    first = generate_event_schedule(config, "P-REPLAY", seed=811)
    SyntheticDataSource(config, participant_id="P-OTHER", seed=811).load()
    second = generate_event_schedule(config, "P-REPLAY", seed=811)
    assert first == second
    assert len(first) == config.session.total_trials
