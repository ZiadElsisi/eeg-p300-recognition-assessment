
"""Baseline correction for event-based EEG epochs."""

from __future__ import annotations

import numpy as np

from imprint.config.settings import EpochSettings
from imprint.processing.epoching import EpochBatch


class BaselineCorrection:
    """Subtract the baseline mean from every epoch and channel."""

    def __init__(self, config: EpochSettings) -> None:
        """Initialize baseline correction settings."""

        if not isinstance(config, EpochSettings):
            raise TypeError("config must be an EpochSettings instance.")

        self.config = config

    def transform(self, epochs: EpochBatch) -> EpochBatch:
        """Return a new batch with baseline-corrected data."""

        if not isinstance(epochs, EpochBatch):
            raise TypeError("epochs must be an EpochBatch instance.")

        sampling_rate = epochs.sampling_rate_hz

        # Check that the baseline interval is inside the epoch.
        if (
            self.config.baseline_start_seconds
            < self.config.epoch_start_seconds
            or self.config.baseline_end_seconds
            > self.config.epoch_end_seconds
            or self.config.baseline_start_seconds
            >= self.config.baseline_end_seconds
        ):
            raise ValueError(
                "Baseline interval must be inside the epoch "
                "and have a positive duration."
            )

        # Convert event-relative times into epoch-relative sample indices.
        start_index = int(
            round(
                (
                    self.config.baseline_start_seconds
                    - self.config.epoch_start_seconds
                )
                * sampling_rate
            )
        )

        end_index = int(
            round(
                (
                    self.config.baseline_end_seconds
                    - self.config.epoch_start_seconds
                )
                * sampling_rate
            )
        )

        # The end index is exclusive.
        if (
            start_index < 0
            or end_index > epochs.n_samples
            or end_index <= start_index
        ):
            raise ValueError(
                "Baseline interval does not contain valid samples "
                "at the current sampling rate."
            )

        # Use floating-point data to avoid integer truncation.
        corrected_data = np.array(
            epochs.data,
            dtype=np.float64,
            copy=True,
        )

        # Calculate one baseline mean for every epoch and channel.
        baseline_means = np.mean(
            corrected_data[:, :, start_index:end_index],
            axis=2,
            keepdims=True,
        )

        # Subtract each mean from its corresponding complete epoch.
        corrected_data -= baseline_means

        return EpochBatch(
            data=corrected_data,
            sampling_rate_hz=epochs.sampling_rate_hz,
            events=epochs.events,
            channels=epochs.channels,
            times=epochs.times,
            signal_unit=epochs.signal_unit,
            recording_id=epochs.recording_id,
        )
