
"""Unit tests for continuous EEG filtering."""

import numpy as np
import pytest

from imprint.config.settings import FilteringSettings
from imprint.core import (
    ChannelInfo,
    ChannelRole,
    EventLabel,
    Recording,
    StimulusEvent,
)
from imprint.processing.filtering import EEGFilter


@pytest.fixture
def settings():
    """Return valid filtering settings."""
    return FilteringSettings(
        filter_type="butterworth",
        low_cutoff_hz=0.1,
        high_cutoff_hz=30.0,
        zero_phase=True,
        filter_order=4,
    )


@pytest.fixture
def channels():
    """Return EEG and EOG channel metadata."""
    return (
        ChannelInfo("Fz", ChannelRole.BRAIN, "V"),
        ChannelInfo("Cz", ChannelRole.BRAIN, "V"),
        ChannelInfo("Pz", ChannelRole.BRAIN, "V"),
        ChannelInfo("EOG", ChannelRole.EYE, "V"),
    )




def make_recording(
    data: np.ndarray,
    sampling_rate: float = 250.0,
    channels: tuple[ChannelInfo, ...] | None = None,
) -> Recording:
    """Create a valid Recording for filtering tests."""

    available_channels = (
        ChannelInfo("Fz", ChannelRole.BRAIN, "V"),
        ChannelInfo("Cz", ChannelRole.BRAIN, "V"),
        ChannelInfo("Pz", ChannelRole.BRAIN, "V"),
        ChannelInfo("EOG", ChannelRole.EYE, "V"),
    )

    # Use supplied channels or select matching default channels.
    if channels is None:
        if data.shape[0] > len(available_channels):
            raise ValueError("Not enough default channel metadata.")
        channels = available_channels[:data.shape[0]]

    # Keep the event inside the recording boundaries.
    sample_index = min(10, data.shape[1] - 1)

    events = (
        StimulusEvent(
            participant_id="participant_1",
            trial_id="trial_1",
            block_id="block_1",
            label=EventLabel.PROBE,
            onset_time_s=sample_index / sampling_rate,
            sample_index=sample_index,
        ),
    )

    return Recording(
        data=data,
        sampling_rate_hz=sampling_rate,
        channels=channels,
        events=events,
        metadata={"source": "test"},
    )




def rms(signal):
    """Calculate root mean square amplitude."""
    return np.sqrt(np.mean(signal**2))


@pytest.mark.parametrize(
    "frequency",
    [
        0.05,  # Below the high-pass cutoff.
        50.0,  # Above the low-pass cutoff.
    ],
)
def test_filter_attenuates_frequencies_outside_band(
    settings,
    frequency,
):
    sampling_rate = 250
    duration = 60

    time = np.arange(
        sampling_rate * duration
    ) / sampling_rate

    signal = np.sin(
        2 * np.pi * frequency * time
    )

    recording = make_recording(
        signal[np.newaxis, :],
        sampling_rate=sampling_rate,
    )

    filtered = EEGFilter(settings).transform(recording)

    # Ignore edge samples affected by filter boundary behavior.
    start = 5 * sampling_rate
    end = -5 * sampling_rate

    original_rms = rms(recording.data[0, start:end])
    filtered_rms = rms(filtered.data[0, start:end])

    attenuation_ratio = filtered_rms / original_rms

    assert attenuation_ratio < 0.20


def test_filter_preserves_frequency_inside_band(settings):
    sampling_rate = 250
    duration = 60

    time = np.arange(
        sampling_rate * duration
    ) / sampling_rate

    signal = np.sin(
        2 * np.pi * 10 * time
    )

    recording = make_recording(
        signal[np.newaxis, :],
        sampling_rate=sampling_rate,
    )

    filtered = EEGFilter(settings).transform(recording)

    start = 5 * sampling_rate
    end = -5 * sampling_rate

    original_rms = rms(recording.data[0, start:end])
    filtered_rms = rms(filtered.data[0, start:end])

    amplitude_ratio = filtered_rms / original_rms

    assert 0.90 < amplitude_ratio < 1.10


def test_filter_preserves_recording_structure(settings, channels):
    data = np.random.default_rng(42).normal(
        0,
        1e-6,
        size=(4, 5000),
    )

    recording = make_recording(
        data,
        channels=channels,
    )

    filtered = EEGFilter(settings).transform(recording)

    assert filtered is not recording
    assert filtered.data.shape == recording.data.shape
    assert filtered.sampling_rate_hz == recording.sampling_rate_hz
    assert filtered.channels == recording.channels
    assert filtered.channel_names == recording.channel_names
    assert filtered.events == recording.events
    assert filtered.metadata == recording.metadata


def test_filter_does_not_modify_original_recording(settings):
    data = np.random.default_rng(42).normal(
        0,
        1e-6,
        size=(2, 5000),
    )

    recording = make_recording(data)
    original_data = recording.data.copy()

    EEGFilter(settings).transform(recording)

    np.testing.assert_array_equal(
        recording.data,
        original_data,
    )


def test_filter_output_contains_only_finite_values(settings):
    data = np.random.default_rng(42).normal(
        0,
        1e-6,
        size=(2, 5000),
    )

    recording = make_recording(data)

    filtered = EEGFilter(settings).transform(recording)

    assert np.isfinite(filtered.data).all()


def test_filter_converts_integer_data_to_float64(settings):
    # Integer input is allowed by the Recording model.
    data = np.random.default_rng(42).integers(
        -100,
        100,
        size=(1, 5000),
    )

    recording = make_recording(data)

    assert np.issubdtype(
        recording.data.dtype,
        np.integer,
    )

    filtered = EEGFilter(settings).transform(recording)

    # The filtered signal must not be stored as integers.
    assert filtered.data.dtype == np.float64

    assert np.isfinite(filtered.data).all()


def test_filter_rejects_non_zero_phase():
    invalid_settings = FilteringSettings(
        filter_type="butterworth",
        low_cutoff_hz=0.1,
        high_cutoff_hz=30.0,
        zero_phase=False,
        filter_order=4,
    )

    recording = make_recording(
        np.ones((1, 5000))
    )

    with pytest.raises(ValueError, match="zero_phase"):
        EEGFilter(invalid_settings).transform(recording)


def test_filter_rejects_invalid_cutoff():
    invalid_settings = FilteringSettings(
        filter_type="butterworth",
        low_cutoff_hz=0.1,
        high_cutoff_hz=150.0,
        zero_phase=True,
        filter_order=4,
    )

    recording = make_recording(
        np.ones((1, 5000)),
        sampling_rate=250,
    )

    with pytest.raises(ValueError):
        EEGFilter(invalid_settings).transform(recording)


def test_filter_rejects_unknown_channel(settings, channels):
    recording = make_recording(
        np.ones((4, 5000)),
        channels=channels,
    )

    eeg_filter = EEGFilter(
        settings,
        channel_names=("UNKNOWN",),
    )

    with pytest.raises(ValueError, match="Unknown channel"):
        eeg_filter.transform(recording)


def test_filter_can_select_specific_channels(settings, channels):
    sampling_rate = 250
    time = np.arange(5000) / sampling_rate

    signal = np.sin(
        2 * np.pi * 10 * time
    )

    data = np.tile(signal, (4, 1))

    recording = make_recording(
        data,
        channels=channels,
    )

    filtered = EEGFilter(
        settings,
        channel_names=("Fz", "Cz"),
    ).transform(recording)

    # Selected channels should be filtered.
    assert not np.array_equal(
        filtered.data[0],
        recording.data[0],
    )

    assert not np.array_equal(
        filtered.data[1],
        recording.data[1],
    )

    # Unselected channels should remain exactly unchanged.
    np.testing.assert_array_equal(
        filtered.data[2],
        recording.data[2],
    )

    np.testing.assert_array_equal(
        filtered.data[3],
        recording.data[3],
    )


def test_filter_rejects_empty_channel_selection(settings):
    recording = make_recording(
        np.ones((1, 5000))
    )

    eeg_filter = EEGFilter(
        settings,
        channel_names=(),
    )

    with pytest.raises(ValueError, match="No channels selected"):
        eeg_filter.transform(recording)


def test_filter_rejects_recording_that_is_too_short(settings):
    recording = make_recording(
        np.ones((1, 5))
    )

    with pytest.raises(ValueError, match="too short"):
        EEGFilter(settings).transform(recording)


def test_filter_uses_default_order_when_not_configured():
    settings = FilteringSettings(
        filter_type="butterworth",
        low_cutoff_hz=0.1,
        high_cutoff_hz=30.0,
        zero_phase=True,
        filter_order=None,
    )

    recording = make_recording(
        np.random.default_rng(42).normal(
            0,
            1e-6,
            size=(1, 5000),
        )
    )

    filtered = EEGFilter(settings).transform(recording)

    assert filtered.data.shape == recording.data.shape
    assert np.isfinite(filtered.data).all()
