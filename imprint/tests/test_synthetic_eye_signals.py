from dataclasses import replace

import numpy as np
import pytest

from imprint.config import load_config
from imprint.core.events import EventLabel
from imprint.core.recording import ChannelRole
from imprint.data.synthetic import SyntheticDataSource, eye_signals, make_calibration
from imprint.data.synthetic.schedule import generate_event_schedule
from imprint.evaluation.ground_truth import Participant, ParticipantCohort, ParticipantCondition
from imprint.evaluation.synthetic_generation import extra_probe_blink_chance, generate_recordings_for_cohort
from imprint.processing.eog_regression import remove_eye_signal

SAMPLING_RATE = 250.0


def make_config(**eye_settings):
    return load_config(overrides={"synthetic_eye": eye_settings})


# One blink alone.


def add_one_blink(settings, *, n_samples=1000, start=200, seed=1):
    signal = np.zeros(n_samples)
    eye_signals._add_blink(signal, start, SAMPLING_RATE, settings, np.random.default_rng(seed))
    return signal


def test_one_blink_has_the_configured_size_length_and_start():
    settings = make_config(blink_size_sd_uv=0, blink_duration_range_ms=[400, 400]).synthetic_eye

    signal = add_one_blink(settings)

    assert signal.max() == pytest.approx(200e-6, rel=1e-3)
    blink_samples = np.flatnonzero(signal)  # 400 ms is 100 samples; the bump starts and ends at zero.
    assert blink_samples[0] == 200 + 1
    assert blink_samples[-1] == 299 - 1


def test_blinks_vary_in_size_and_length():
    settings = make_config().synthetic_eye

    signals = [add_one_blink(settings, seed=seed) for seed in range(500)]

    sizes_uv = np.array([signal.max() for signal in signals]) * 1e6
    lengths_ms = np.array([np.count_nonzero(signal) + 2 for signal in signals]) / SAMPLING_RATE * 1000
    assert sizes_uv.mean() == pytest.approx(200, abs=6)
    assert sizes_uv.std() == pytest.approx(40, abs=5)
    assert 200 <= lengths_ms.min() < 210
    assert 390 < lengths_ms.max() <= 400


def test_a_blink_is_cut_off_at_the_end_of_the_recording():
    settings = make_config().synthetic_eye

    assert add_one_blink(settings, n_samples=210)[201:].all()
    assert not add_one_blink(settings, n_samples=150).any()


def test_two_blinks_that_overlap_are_added_together():
    settings = make_config(blink_size_sd_uv=0).synthetic_eye
    signal = np.zeros(1000)
    for _ in range(2):
        eye_signals._add_blink(signal, 200, SAMPLING_RATE, settings, np.random.default_rng(1))

    np.testing.assert_allclose(signal, 2 * add_one_blink(settings))


# Ordinary blinks alone.


def make_schedule(config, participant_id="P001"):
    events = tuple(generate_event_schedule(config, participant_id, seed=3))
    return events, events[-1].sample_index + 500


def ordinary_blinks(config, events, n_samples, *, seed=1):
    return eye_signals._ordinary_blinks(
        n_samples, SAMPLING_RATE, events, config.synthetic_eye, np.random.default_rng(seed)
    )


def blink_starts(signal, *, above_v=1e-6):
    """First sample of each stretch above the level."""
    return np.flatnonzero(np.diff((signal > above_v).astype(int)) == 1) + 1


def test_the_average_blink_rate_matches_the_setting_and_people_differ():
    config = make_config(blink_size_sd_uv=0)
    events, n_samples = make_schedule(config)
    minutes = n_samples / SAMPLING_RATE / 60

    rates = [blink_starts(ordinary_blinks(config, events, n_samples, seed=seed)).size / minutes for seed in range(200)]

    assert np.mean(rates) == pytest.approx(12, abs=1)
    assert np.std(rates) > 2


def test_ordinary_blinks_start_about_600_ms_after_a_picture():
    config = make_config(blink_size_sd_uv=0)
    events, n_samples = make_schedule(config)
    pictures = np.array([event.sample_index for event in events])

    delays_ms = []
    for seed in range(20):
        starts = blink_starts(ordinary_blinks(config, events, n_samples, seed=seed), above_v=0)
        latest_picture = pictures[np.searchsorted(pictures, starts, side="right") - 1]
        delays_ms.extend((starts - latest_picture) / SAMPLING_RATE * 1000)

    assert np.mean(delays_ms) == pytest.approx(600, abs=20)
    assert np.std(delays_ms) == pytest.approx(200, abs=20)


def test_ordinary_blinks_do_not_depend_on_the_picture_type():
    config = make_config()
    events, n_samples = make_schedule(config)
    all_probe = tuple(replace(event, label=EventLabel.PROBE) for event in events)

    np.testing.assert_array_equal(
        ordinary_blinks(config, events, n_samples), ordinary_blinks(config, all_probe, n_samples)
    )


def test_a_rate_of_zero_gives_no_blinks():
    config = make_config(blinks_per_minute=0)

    assert not ordinary_blinks(config, *make_schedule(config)).any()


# Deliberate Probe blinks alone.


def probe_blinks(config, events, n_samples, *, chance=0.6, seed=1):
    return eye_signals._probe_blinks(
        n_samples, SAMPLING_RATE, events, chance, config.synthetic_eye, np.random.default_rng(seed)
    )


def test_deliberate_blinks_follow_about_60_percent_of_probe_pictures_and_no_others():
    config = make_config(blink_size_sd_uv=0)
    events, n_samples = make_schedule(config)
    pictures = np.array([event.sample_index for event in events])
    probe_count = sum(event.label is EventLabel.PROBE for event in events)

    shares, delays_ms = [], []
    for seed in range(50):
        starts = blink_starts(probe_blinks(config, events, n_samples, seed=seed), above_v=0)
        latest = np.searchsorted(pictures, starts, side="right") - 1
        assert all(events[index].label is EventLabel.PROBE for index in latest)
        shares.append(starts.size / probe_count)
        delays_ms.extend((starts - pictures[latest]) / SAMPLING_RATE * 1000)

    assert np.mean(shares) == pytest.approx(0.6, abs=0.03)
    assert 300 <= min(delays_ms) and max(delays_ms) <= 608  # Up to two samples of 4 ms after 600 ms.


def test_a_chance_of_zero_gives_no_deliberate_blinks():
    config = make_config()

    assert not probe_blinks(config, *make_schedule(config), chance=0).any()


def test_only_deliberate_blinkers_get_extra_probe_blinks():
    settings = make_config().synthetic_eye

    chances = {condition: extra_probe_blink_chance(condition, settings) for condition in ParticipantCondition}

    assert chances.pop(ParticipantCondition.DELIBERATE_PROBE_BLINKERS) == 0.6
    assert set(chances.values()) == {0.0}


# Sideways eye movements alone.


def eye_movements(config, n_samples=300_000, *, seed=1):
    return eye_signals._eye_movements(n_samples, SAMPLING_RATE, config.synthetic_eye, np.random.default_rng(seed))


def test_eye_movements_stay_within_the_configured_size():
    signal = eye_movements(make_config())

    assert 28e-6 < np.ptp(signal) <= 30e-6
    assert np.abs(signal).max() <= 15e-6
    assert signal[0] == 0  # The person starts by looking straight ahead.


def test_the_eyes_move_about_every_three_seconds_and_stay_still_between():
    signal = eye_movements(make_config())

    movements = np.count_nonzero(np.diff(signal))
    assert signal.size / SAMPLING_RATE / movements == pytest.approx(3.0, abs=0.4)


def test_a_size_of_zero_gives_no_eye_movements():
    assert not eye_movements(make_config(eye_movement_max_uv=0)).any()


# All parts together, in a complete simulated session.

NO_BLINKS = {"blinks_per_minute": 0}
NO_MOVEMENTS = {"eye_movement_max_uv": 0}


def make_session(config, participant_id="P001"):
    events, _ = make_schedule(config, participant_id)
    return SyntheticDataSource(config, events=events, participant_id=participant_id, seed=3).load()


def added_eye_signals(**eye_settings):
    """Return what the eye signals added to each channel, by name."""
    recording = make_session(make_config(**eye_settings))
    without_eyes = make_session(make_config(**NO_BLINKS, **NO_MOVEMENTS))
    return dict(zip(recording.channel_names, recording.data - without_eyes.data))


def test_blinks_and_movements_go_to_their_own_eye_channel():
    only_blinks = added_eye_signals(**NO_MOVEMENTS)
    only_movements = added_eye_signals(**NO_BLINKS)

    assert only_blinks["EYE_VERTICAL"].max() > 100e-6
    assert not only_blinks["EYE_HORIZONTAL"].any()
    assert only_movements["EYE_HORIZONTAL"].max() > 10e-6
    assert not only_movements["EYE_VERTICAL"].any()


def test_every_brain_channel_gets_its_share_of_both():
    config = make_config()
    added = added_eye_signals()

    blink_shares = dict(config.synthetic_eye.blink_shares)
    movement_shares = dict(config.synthetic_eye.eye_movement_shares)
    for name in config.signal.brain_channels:
        expected = blink_shares[name] * added["EYE_VERTICAL"] + movement_shares[name] * added["EYE_HORIZONTAL"]
        np.testing.assert_allclose(added[name], expected, atol=1e-15)


def test_the_same_seed_repeats_and_another_person_differs():
    config = make_config()

    np.testing.assert_array_equal(make_session(config).data, make_session(config).data)
    first, second = (make_session(config, person) for person in ("P001", "P002"))
    assert first.data[7].max() != second.data[7].max()


def test_deliberate_blinks_keep_everything_else_and_do_not_add_up():
    config = make_config(blink_size_sd_uv=0)
    events, _ = make_schedule(config)
    ordinary, deliberate = (
        SyntheticDataSource(config, events=events, participant_id="P001", seed=3, extra_probe_blink_chance=chance).load()
        for chance in (0.0, 1.0)
    )
    extra = deliberate.data - ordinary.data

    assert extra[7].max() > 100e-6
    assert extra[7].min() >= 0
    assert extra[7].max() <= 200e-6 + 1e-12
    assert not extra[6].any()


def test_a_cohort_gives_extra_probe_blinks_only_to_the_deliberate_blinker():
    config = make_config(blinks_per_minute=0)
    people = {"P001": ParticipantCondition.KNOWING, "P002": ParticipantCondition.DELIBERATE_PROBE_BLINKERS}
    cohort = ParticipantCohort(tuple(Participant(*person) for person in people.items()), seed=3)

    recordings = generate_recordings_for_cohort(config, cohort, seed=3)

    assert recordings["P001"].data[7].max() < 100e-6
    assert recordings["P002"].data[7].max() > 150e-6


def test_the_recording_does_not_show_who_blinks_on_purpose():
    config = make_config()
    events, _ = make_schedule(config)
    metadata = [
        SyntheticDataSource(config, events=events, participant_id="P001", seed=3, extra_probe_blink_chance=chance).load().metadata
        for chance in (0.0, 0.6)
    ]

    assert metadata[0] == metadata[1]


def test_two_eye_channels_are_required():
    config = make_config()
    recording = make_session(config)
    channels = tuple(
        replace(channel, role=ChannelRole.OTHER) if channel.name == "EYE_VERTICAL" else channel
        for channel in recording.channels
    )

    with pytest.raises(ValueError, match="two eye channels"):
        eye_signals.generate_eye_signals(
            n_samples=recording.n_samples,
            sampling_rate_hz=SAMPLING_RATE,
            channels=channels,
            events=recording.events,
            settings=config.synthetic_eye,
            rng=np.random.default_rng(1),
        )


# The calibration recording.

QUIET = {"synthetic": {"brain_noise_uv": 0, "alpha_uv": 0, "line_noise_uv": 0, "drift_uv": 0}}
NO_EYES = {"synthetic_eye": {"blinks_per_minute": 0, "eye_movement_max_uv": 0}}


def make_person_session(config, participant_id="P001", seed=3):
    events = tuple(generate_event_schedule(config, participant_id, seed=seed))
    return SyntheticDataSource(config, events=events, participant_id=participant_id, seed=seed).load()


def test_first_half_is_blinks_and_second_half_is_looking_right_and_left():
    config = load_config(overrides=QUIET)
    calibration = make_calibration(make_person_session(config), config)
    pz, horizontal, vertical = calibration.data[[2, 6, 7]]

    assert calibration.duration_s == 60
    blink_starts = np.flatnonzero((vertical[:-1] == 0) & (vertical[1:] > 0))
    np.testing.assert_array_equal(blink_starts, np.arange(0, 7500, 500))  # one every 2 s
    assert not vertical[7500:].any()
    assert not horizontal[:7500].any()
    np.testing.assert_allclose(horizontal[7500:8000], [90e-6] * 250 + [-90e-6] * 250)
    np.testing.assert_allclose(pz, 0.05 * vertical + 0.01 * horizontal, atol=1e-18)


def test_it_belongs_to_the_session_but_is_not_a_copy_of_it():
    config = load_config()
    session = make_person_session(config)
    calibration = make_calibration(session, config)

    assert calibration.channels == session.channels
    assert calibration.events == ()
    for name in ("participant_id", "session_id", "seed"):
        assert calibration.metadata[name] == session.metadata[name]
    same_minute = session.data[2, :calibration.n_samples]
    assert abs(np.corrcoef(same_minute, calibration.data[2])[0, 1]) < 0.2


def test_the_same_session_repeats_and_another_person_or_seed_differs():
    config = load_config()
    first, again, person, seed = (
        make_calibration(make_person_session(config, *who), config).data
        for who in (("P001", 3), ("P001", 3), ("P002", 3), ("P001", 4))
    )

    np.testing.assert_array_equal(first, again)
    assert not np.array_equal(first, person)
    assert not np.array_equal(first, seed)


@pytest.mark.parametrize("channel", [0, 1, 2])  # Fz, Cz, Pz
def test_it_removes_most_of_each_blink(channel):
    config = load_config()
    session = make_person_session(config)
    no_eyes = make_person_session(load_config(overrides=NO_EYES))

    cleaned = remove_eye_signal(session, make_calibration(session, config), config.eog_regression)

    in_blinks = session.data[7] > 150e-6
    before = np.abs(session.data - no_eyes.data)[channel, in_blinks].mean()
    after = np.abs(cleaned.data - no_eyes.data)[channel, in_blinks].mean()
    assert after < 0.5 * before
