
"""Tests for event-based EEG epoch extraction."""

import numpy as np
import pytest

from imprint.config.settings import EpochSettings
from imprint.core.events import EventLabel, StimulusEvent
from imprint.core.recording import (
    ChannelInfo,
    ChannelRole,
    Recording,
)
from imprint.processing.epoching import EEGEpoching, EpochBatch


def make_settings(start=-0.2, end=0.3):
    """Create test epoch settings."""
    return EpochSettings(
        epoch_start_seconds=start,
        epoch_end_seconds=end,
        baseline_start_seconds=start,
        baseline_end_seconds=0.0,
    )


def make_event(
    sample_index,
    label=EventLabel.TARGET,
    trial_id="trial-1",
):
    """Create a test stimulus event."""
    return StimulusEvent(
        participant_id="participant-1",
        trial_id=trial_id,
        block_id="block-1",
        label=label,
        onset_time_s=sample_index / 100,
        sample_index=sample_index,
    )


def make_recording(events=None):
    """Create a synthetic two-channel EEG recording."""

    sampling_rate = 100

    data = np.vstack([
        np.arange(1000, dtype=float),
        np.arange(1000, dtype=float) + 1000,
    ])

    channels = (
        ChannelInfo(
            name="Cz",
            role=ChannelRole.BRAIN,
            unit="V",
        ),
        ChannelInfo(
            name="Pz",
            role=ChannelRole.BRAIN,
            unit="V",
        ),
    )

    return Recording(
        data=data,
        sampling_rate_hz=sampling_rate,
        channels=channels,
        events=tuple(events or ()),
        metadata={},
    )


def test_epoching_output_shape():
    """Extracted epochs must have the expected dimensions."""

    recording = make_recording([
        make_event(200),
        make_event(500),
    ])

    epoching = EEGEpoching(make_settings())
    result = epoching.transform(recording)

    assert isinstance(result, EpochBatch)
    assert result.data.shape == (2, 2, 50)
    assert result.n_epochs == 2
    assert result.n_channels == 2
    assert result.n_samples == 50


def test_epoching_extracts_correct_samples():
    """Each epoch must be centered on its event sample index."""

    recording = make_recording([
        make_event(200),
    ])

    result = EEGEpoching(make_settings()).transform(recording)

    # -0.2 seconds * 100 Hz = -20 samples.
    # 0.3 seconds * 100 Hz = 30 samples.
    # End index is exclusive.
    expected = recording.data[:, 180:230]

    np.testing.assert_array_equal(
        result.data[0],
        expected,
    )


def test_epoching_preserves_event_labels():
    """Extracted epochs must preserve their original labels."""

    events = [
        make_event(200, EventLabel.TARGET, "trial-1"),
        make_event(400, EventLabel.PROBE, "trial-2"),
        make_event(600, EventLabel.IRRELEVANCE, "trial-3"),
    ]

    recording = make_recording(events)
    result = EEGEpoching(make_settings()).transform(recording)

    assert result.labels == (
        EventLabel.TARGET,
        EventLabel.PROBE,
        EventLabel.IRRELEVANCE,
    )


def test_epoching_preserves_event_identity():
    """Participant, trial, and block identities must be preserved."""

    events = [
        StimulusEvent(
            participant_id="participant-A",
            trial_id="trial-10",
            block_id="block-2",
            label=EventLabel.TARGET,
            onset_time_s=2.0,
            sample_index=200,
        ),
        StimulusEvent(
            participant_id="participant-B",
            trial_id="trial-20",
            block_id="block-3",
            label=EventLabel.PROBE,
            onset_time_s=4.0,
            sample_index=400,
        ),
    ]

    recording = make_recording(events)
    result = EEGEpoching(make_settings()).transform(recording)

    assert result.participant_ids == (
        "participant-A",
        "participant-B",
    )

    assert result.trial_ids == (
        "trial-10",
        "trial-20",
    )

    assert result.block_ids == (
        "block-2",
        "block-3",
    )


def test_epoching_rejects_epoch_before_recording_start():
    """An epoch extending before the recording must raise an error."""

    recording = make_recording([
        make_event(10),
    ])

    epoching = EEGEpoching(make_settings())

    with pytest.raises(ValueError, match="exceeds recording boundaries"):
        epoching.transform(recording)


def test_epoching_rejects_epoch_after_recording_end():
    """An epoch extending after the recording must raise an error."""

    recording = make_recording([
        make_event(980),
    ])

    epoching = EEGEpoching(make_settings())

    with pytest.raises(ValueError, match="exceeds recording boundaries"):
        epoching.transform(recording)


def test_epoching_supports_empty_events():
    """An empty event collection must return an empty 3D array."""

    recording = make_recording()

    result = EEGEpoching(make_settings()).transform(recording)

    assert result.data.shape == (0, 2, 50)
    assert result.n_epochs == 0
    assert result.events == ()


def test_epoching_uses_updated_settings():
    """Changing epoch settings must change the extracted epoch length."""

    recording = make_recording([
        make_event(500),
    ])

    first_settings = make_settings(
        start=-0.2,
        end=0.3,
    )

    second_settings = make_settings(
        start=-0.1,
        end=0.5,
    )

    first_result = EEGEpoching(
        first_settings
    ).transform(recording)

    second_result = EEGEpoching(
        second_settings
    ).transform(recording)

    assert first_result.n_samples == 50
    assert second_result.n_samples == 60


def test_epoching_does_not_modify_original_recording():
    """Epoch extraction must not modify the original signal."""

    recording = make_recording([
        make_event(200),
    ])

    original_data = recording.data.copy()

    EEGEpoching(make_settings()).transform(recording)

    np.testing.assert_array_equal(
        recording.data,
        original_data,
    )


def test_epoch_batch_data_is_read_only():
    """Extracted epoch data must be protected from modification."""

    recording = make_recording([
        make_event(200),
    ])

    result = EEGEpoching(make_settings()).transform(recording)

    assert result.data.flags.writeable is False

    with pytest.raises(ValueError):
        result.data[0, 0, 0] = 999
