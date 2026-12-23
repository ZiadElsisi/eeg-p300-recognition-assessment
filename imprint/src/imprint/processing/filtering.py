
"""Continuous EEG filtering utilities."""

from __future__ import annotations

from numbers import Integral
from typing import Sequence

import numpy as np
from scipy.signal import butter, sosfiltfilt

from imprint.config.settings import FilteringSettings


# Provisional default because the project configuration
# does not specify a filter order yet.
DEFAULT_FILTER_ORDER = 4


class EEGFilter:
    """Apply zero-phase Butterworth band-pass filtering to EEG recordings.

    All channels are filtered by default, including EOG channels.
    Pass channel_names to filter only selected channels.
    """

    def __init__( ## The filter constructor only takes the settings as parameters
        self,
        config: FilteringSettings,
        channel_names: Sequence[str] | None = None,
    ) -> None:
        self.config = config

        if channel_names is None:
            self.channel_names = None
        else:
            names = tuple(channel_names)

            if any(
                not isinstance(name, str) or not name.strip()
                for name in names
            ):
                raise ValueError(
                    "Channel names must be non-empty strings."
                )

            if len(names) != len(set(names)):
                raise ValueError(
                    "Channel names must not contain duplicates."
                )

            self.channel_names = names

    def transform(self, recording):
        """Return a filtered Recording without modifying the original."""

        sampling_rate = recording.sampling_rate_hz

        # Validate the centralized filtering configuration.
        self.config.validate(sampling_rate)

        if self.config.zero_phase is not True:
            raise ValueError(
                "EEGFilter requires zero_phase=True."
            )

        # Use the configured order or the provisional default.
        filter_order = (
            self.config.filter_order
            if self.config.filter_order is not None
            else DEFAULT_FILTER_ORDER
        )

        if (
            isinstance(filter_order, bool)
            or not isinstance(filter_order, Integral)
            or filter_order <= 0
        ):
            raise ValueError(
                "Filter order must be a positive integer."
            )

        filter_order = int(filter_order)

        # Design a Butterworth band-pass filter using SOS.
        sos = butter(
            filter_order,
            [
                self.config.low_cutoff_hz,
                self.config.high_cutoff_hz,
            ],
            btype="bandpass",
            fs=sampling_rate,
            output="sos",
        )

        # Always use floating-point data.
        # This prevents integer truncation during filtering.
        filtered_data = np.array(
            recording.data,
            dtype=np.float64,
            copy=True,
        )

        # Select the channels that should be filtered.
        if self.channel_names is None:
            selected_indices = list(
                range(recording.n_channels)
            )

        else:
            available_names = recording.channel_names

            unknown_names = (
                set(self.channel_names) - set(available_names)
            )

            if unknown_names:
                raise ValueError(
                    f"Unknown channel names: {sorted(unknown_names)}"
                )

            selected_indices = [
                index
                for index, channel in enumerate(recording.channels)
                if channel.name in self.channel_names
            ]

        if not selected_indices:
            raise ValueError(
                "No channels selected for filtering."
            )

        # Apply forward-backward filtering along the samples axis.
        try:
            filtered_data[selected_indices] = sosfiltfilt(
                sos,
                filtered_data[selected_indices],
                axis=1,
            )

        except ValueError as exc:
            raise ValueError(
                "Could not apply zero-phase filtering. "
                "The recording may be too short for the selected "
                "filter settings."
            ) from exc

        # Ensure that the output contains valid numerical values.
        if not np.isfinite(filtered_data).all():
            raise ValueError(
                "Filtering produced non-finite signal values."
            )

        # Reconstruct the same Recording type.
        # Events, channels, sampling rate, and metadata are preserved.
        return type(recording)(
            data=filtered_data,
            sampling_rate_hz=recording.sampling_rate_hz,
            channels=recording.channels,
            events=recording.events,
            metadata=recording.metadata,
        )
