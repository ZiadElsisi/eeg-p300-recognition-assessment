
"""Tests for EEG baseline correction."""

import numpy as np
import pytest

from imprint.config.settings import EpochSettings
from imprint.core.events import EventLabel, StimulusEvent
from imprint.processing.baseline import BaselineCorrection
from imprint.processing.epoching import EpochBatch


def make_events():
    """Create sample events for testing."""

    return (
        StimulusEvent(
            participant_id="P01",
            trial_id="T01",
            block_id="B01",
            label=EventLabel.TARGET,
            onset_time_s=1.0,
            sample_index=100,
        ),
        StimulusEvent(
            participant_id="P02",
            trial_id="T02",
            block_id="B01",
            label=EventLabel.PROBE,
            onset_time_s=2.0,
            sample_index=200,
        ),
    )


def make_settings():
    """Create settings with a 200 ms baseline interval."""

    return EpochSettings(
        epoch_start_seconds=-0.2,
        epoch_end_seconds=0.2,
        baseline_start_seconds=-0.2,
        baseline_end_seconds=0.0,
    )


def make_epochs():
    """Create two epochs with two channels each."""

    data = np.array(
        [
            [
                [4.0, 6.0, 8.0, 10.0],
                [10.0, 14.0, 20.0, 22.0],
            ],
            [
                [2.0, 4.0, 10.0, 12.0],
                [6.0, 10.0, 12.0, 14.0],
            ],
        ]
    )

    return EpochBatch(
        data=data,
        sampling_rate_hz=10.0,
        events=make_events(),
    )


def test_baseline_mean_becomes_zero():
    """The corrected baseline mean should be approximately zero."""

    epochs = make_epochs()
    correction = BaselineCorrection(make_settings())

    result = correction.transform(epochs)

    # The first two samples belong to the baseline interval.
    baseline = result.data[:, :, :2]
    means = np.mean(baseline, axis=2)

    np.testing.assert_allclose(means, 0.0, atol=1e-12)


def test_baseline_correction_values():
    """Each channel should have its own baseline mean."""

    epochs = make_epochs()
    correction = BaselineCorrection(make_settings())

    result = correction.transform(epochs)

    expected = np.array(
        [
            [
                [-1.0, 1.0, 3.0, 5.0],
                [-2.0, 2.0, 8.0, 10.0],
            ],
            [
                [-1.0, 1.0, 7.0, 9.0],
                [-2.0, 2.0, 4.0, 6.0],
            ],
        ]
    )

    np.testing.assert_allclose(result.data, expected)


def test_each_epoch_is_corrected_independently():
    """Different epochs should use different baseline means."""

    epochs = make_epochs()
    result = BaselineCorrection(make_settings()).transform(epochs)

    assert not np.array_equal(
        result.data[0],
        result.data[1],
    )


def test_original_epochs_are_not_modified():
    """Baseline correction must not change the input batch."""

    epochs = make_epochs()
    original = epochs.data.copy()

    BaselineCorrection(make_settings()).transform(epochs)

    np.testing.assert_array_equal(epochs.data, original)


def test_metadata_is_preserved():
    """The output should preserve event identities and labels."""

    epochs = make_epochs()
    result = BaselineCorrection(make_settings()).transform(epochs)

    assert result.events == epochs.events
    assert result.labels == epochs.labels
    assert result.participant_ids == epochs.participant_ids
    assert result.trial_ids == epochs.trial_ids
    assert result.block_ids == epochs.block_ids
    assert result.sampling_rate_hz == epochs.sampling_rate_hz


def test_invalid_baseline_interval_is_rejected():
    """A baseline interval outside the epoch should be rejected."""

    with pytest.raises(ValueError):
        EpochSettings(
            epoch_start_seconds=-0.2,
            epoch_end_seconds=0.2,
            baseline_start_seconds=-0.3,
            baseline_end_seconds=0.0,
        )


def test_baseline_with_no_samples_is_rejected():
    """A valid time interval may still contain no samples."""

    settings = EpochSettings(
        epoch_start_seconds=-0.5,
        epoch_end_seconds=0.5,
        baseline_start_seconds=-0.1,
        baseline_end_seconds=0.0,
    )

    epochs = EpochBatch(
        data=np.zeros((1, 1, 2)),
        sampling_rate_hz=2.0,
        events=(make_events()[0],),
    )

    correction = BaselineCorrection(settings)

    with pytest.raises(ValueError, match="does not contain valid samples"):
        correction.transform(epochs)


def test_empty_epoch_batch_is_supported():
    """An empty batch should keep its shape after correction."""

    settings = make_settings()

    epochs = EpochBatch(
        data=np.empty((0, 2, 4)),
        sampling_rate_hz=10.0,
        events=(),
    )

    result = BaselineCorrection(settings).transform(epochs)

    assert result.data.shape == (0, 2, 4)
    assert result.n_epochs == 0


def test_output_data_is_read_only():
    """The returned epoch data should remain protected."""

    epochs = make_epochs()
    result = BaselineCorrection(make_settings()).transform(epochs)

    assert not result.data.flags.writeable
