"""Tests for removing the eye signal from the brain channels."""

from dataclasses import replace

import numpy as np
import pytest

from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, Recording, StimulusEvent
from imprint.processing import eog_regression

# Volts reaching (Fz, Pz) for each volt at the horizontal and vertical eye channels.
SLOPES = np.array([[0.10, 0.02], [0.30, 0.08]])
CHANNELS = (
    ChannelInfo("Fz", ChannelRole.BRAIN),
    ChannelInfo("Pz", ChannelRole.BRAIN),
    ChannelInfo("EYE_HORIZONTAL", ChannelRole.EYE),
    ChannelInfo("EYE_VERTICAL", ChannelRole.EYE),
)



def remove_eye_signal(recording, calibration):
    return eog_regression.remove_eye_signal(recording, calibration, load_config().eog_regression)


def make_recording(seed, recording_id, *, brain=0.0, offset=0.0, n_samples=1000, **metadata):
    """Brain activity plus a known share of two random eye signals."""
    eyes = np.random.default_rng(seed).normal(scale=100e-6, size=(2, n_samples)) + offset
    data = np.vstack((brain + SLOPES.T @ eyes, eyes))
    ids = {"participant_id": "P001", "session_id": "session-1", "recording_id": recording_id}
    return Recording(data, 250.0, CHANNELS, (), {**ids, **metadata})


def test_removes_the_eye_signal_and_keeps_brain_activity():
    calibration = make_recording(1, "calibration")
    brain = 10e-6 * np.sin(np.arange(1000) / 20)
    recording = make_recording(2, "session", brain=brain)

    corrected = remove_eye_signal(recording, calibration)

    # The correction is centered on the calibration, so a constant shift may remain.
    remaining = corrected.data[:2] - brain
    np.testing.assert_allclose(remaining - remaining[:, :1], 0, atol=1e-15)


def test_a_large_constant_eye_offset_does_not_hide_the_eye_signal():
    calibration = make_recording(1, "calibration", offset=5.0)
    recording = make_recording(2, "session", offset=5.0)

    corrected = remove_eye_signal(recording, calibration)

    assert np.ptp(corrected.data[:2], axis=1).max() < 1e-12


def test_changes_only_the_brain_channels():
    event = StimulusEvent(
        participant_id="P001", trial_id="trial-1", stimulus_id="stimulus-1", block_id="block-1",
        label=EventLabel.PROBE, onset_time_s=1.0, sample_index=250,
    )
    recording = replace(make_recording(2, "session"), events=(event,))
    before = recording.data.copy()

    corrected = remove_eye_signal(recording, make_recording(1, "calibration"))

    np.testing.assert_array_equal(corrected.data[2:], before[2:])
    np.testing.assert_array_equal(recording.data, before)
    assert corrected.events == recording.events
    assert corrected.metadata == recording.metadata
    assert corrected.channels == recording.channels


@pytest.mark.parametrize("metadata, message", [
    ({"participant_id": "P002"}, "same participant"),
    ({"session_id": "session-2"}, "same participant and session"),
    ({"session_id": None}, "session_id"),
    ({"participant_id": None}, "participant"),
])
def test_refuses_a_calibration_from_someone_else_or_another_session(metadata, message):
    calibration = make_recording(1, "calibration", **metadata)
    with pytest.raises(ValueError, match=message):
        remove_eye_signal(make_recording(2, "session"), calibration)


def test_refuses_a_different_layout_or_sampling_rate():
    recording = make_recording(2, "session")
    calibration = make_recording(1, "calibration")
    reordered = replace(calibration, channels=(CHANNELS[1], CHANNELS[0], *CHANNELS[2:]))
    for other in (reordered, replace(calibration, sampling_rate_hz=500.0)):
        with pytest.raises(ValueError, match="channels and sampling rate"):
            remove_eye_signal(recording, other)


def test_refuses_to_correct_a_recording_with_itself():
    recording = make_recording(1, "session")
    same_id = make_recording(2, "session")
    copy = make_recording(1, "calibration")
    for calibration in (recording, same_id, copy):
        with pytest.raises(ValueError, match="separate"):
            remove_eye_signal(recording, calibration)


def _calibration_with(change):
    calibration = make_recording(1, "calibration")
    data = calibration.data.copy()
    change(data)
    return replace(calibration, data=data)


def _constant_eye(data):
    data[3] = 1e-6


def _similar_eyes(data):
    data[3] = 2 * data[2]


@pytest.mark.parametrize("change, message", [
    (_constant_eye, "constant"), (_similar_eyes, "too similar"),
])
def test_refuses_unusable_calibration_signals(change, message):
    with pytest.raises(ValueError, match=message):
        remove_eye_signal(make_recording(2, "session"), _calibration_with(change))


def test_refuses_a_session_with_a_dead_eye_channel():
    recording = make_recording(2, "session")
    data = recording.data.copy()
    _constant_eye(data)
    with pytest.raises(ValueError, match="constant"):
        remove_eye_signal(replace(recording, data=data), make_recording(1, "calibration"))


def test_refuses_too_few_calibration_samples():
    recording = make_recording(2, "session")
    with pytest.raises(ValueError, match="too short"):
        remove_eye_signal(recording, make_recording(1, "calibration", n_samples=20))


def test_alpha_waves_in_the_eye_channels_are_not_mistaken_for_eye_signal():
    calibration = make_recording(1, "calibration", n_samples=15000)
    alpha = 50e-6 * np.sin(2 * np.pi * 10 * np.arange(15000) / 250)
    calibration = replace(calibration, data=calibration.data + alpha)  # The same wave in every channel.
    recording = make_recording(2, "session")

    corrected = remove_eye_signal(recording, calibration)

    assert np.ptp(corrected.data[:2], axis=1).max() < 0.05 * np.ptp(recording.data[:2], axis=1).min()


@pytest.mark.parametrize("role", [ChannelRole.EYE, ChannelRole.BRAIN])
def test_refuses_recordings_without_eye_or_brain_channels(role):
    channels = tuple(replace(channel, role=role) for channel in CHANNELS)
    recording = replace(make_recording(2, "session"), channels=channels)
    calibration = replace(make_recording(1, "calibration"), channels=channels)
    with pytest.raises(ValueError, match="eye and brain channels"):
        remove_eye_signal(recording, calibration)
