
"""Event-based EEG epoch extraction utilities."""

from __future__ import annotations

from dataclasses import dataclass
from numbers import Integral
from typing import Tuple

import numpy as np

from imprint.config.settings import EpochSettings


@dataclass(frozen=True)
class EpochBatch:
    """A collection of EEG epochs with their original event identities."""

    data: np.ndarray ## 3 Dimention array (epoch,channel,sample)
    sampling_rate_hz: float
    events: tuple
    channels: tuple = ()
    times: np.ndarray | None = None
    signal_unit: str = "V"
    recording_id: str | None = None

    def __post_init__(self) -> None:
        """Validate and protect the epoch data."""

        data = np.asarray(self.data)

        if data.ndim != 3:
            raise ValueError(
                "Epoch data must have shape "
                "(epochs, channels, samples)."
            )

        if not np.issubdtype(data.dtype, np.number):
            raise ValueError("Epoch data must be numeric.")

        if not np.isfinite(data).all():
            raise ValueError("Epoch data must contain finite values.")

        if (
            isinstance(self.sampling_rate_hz, bool)
            or not np.isfinite(self.sampling_rate_hz)
            or self.sampling_rate_hz <= 0
        ):
            raise ValueError("Sampling rate must be positive and finite.")

        events = tuple(self.events)

        if len(events) != data.shape[0]:
            raise ValueError(
                "The number of events must match the number of epochs."
            )

        # Store a protected copy of the epoch data.
        data = np.array(data, copy=True)
        data.setflags(write=False)

        times = self.times
        if times is not None:
            times = np.asarray(times, dtype=np.float64)
            if times.ndim != 1 or times.size != data.shape[2] or not np.isfinite(times).all():
                raise ValueError("Epoch times must be finite and match the sample dimension.")
            times = np.array(times, copy=True)
            times.setflags(write=False)

        object.__setattr__(self, "data", data)
        object.__setattr__(self, "events", events)
        object.__setattr__(self, "times", times)

    @property
    def n_epochs(self) -> int:
        """Return the number of extracted epochs."""
        return self.data.shape[0]

    @property
    def n_channels(self) -> int:
        """Return the number of channels."""
        return self.data.shape[1]

    @property
    def n_samples(self) -> int:
        """Return the number of samples in each epoch."""
        return self.data.shape[2]

    @property
    def labels(self) -> tuple:
        """Return the labels associated with the epochs."""
        return tuple(event.label for event in self.events)

    @property
    def participant_ids(self) -> tuple:
        """Return participant identities."""
        return tuple(event.participant_id for event in self.events)

    @property
    def trial_ids(self) -> tuple:
        """Return trial identities."""
        return tuple(event.trial_id for event in self.events)

    @property
    def block_ids(self) -> tuple:
        """Return block identities."""
        return tuple(event.block_id for event in self.events)


class EEGEpoching:
    """Extract fixed-length EEG epochs around stimulus events.

    Epoch boundaries are defined relative to each event's sample index.
    The end boundary is exclusive.

    Baseline correction is intentionally not performed here.
    """

    def __init__(self, config: EpochSettings) -> None:
        self.config = config

        if not isinstance(config, EpochSettings):
            raise TypeError(
                "config must be an EpochSettings instance."
            )

    def transform(self, recording) -> EpochBatch:
        """Extract one epoch for every event in the recording."""

        sampling_rate = recording.sampling_rate_hz

        # Convert configured time boundaries into sample offsets.
        start_offset = int(
            round(self.config.epoch_start_seconds * sampling_rate)
        )

        end_offset = int(
            round(self.config.epoch_end_seconds * sampling_rate)
        )

        if end_offset <= start_offset:
            raise ValueError(
                "Epoch duration must contain at least one sample."
            )

        epoch_length = end_offset - start_offset

        epochs = []

        # Extract epochs in the original event order.
        for event in recording.events:
            event_index = event.sample_index

            start_index = event_index + start_offset
            stop_index = event_index + end_offset

            # Reject incomplete epochs instead of silently clipping them.
            if start_index < 0 or stop_index > recording.n_samples:
                raise ValueError(
                    "Epoch exceeds recording boundaries for event "
                    f"(participant={event.participant_id}, "
                    f"trial={event.trial_id}, "
                    f"block={event.block_id}, "
                    f"sample_index={event_index}). "
                    f"Requested samples [{start_index}, {stop_index}), "
                    f"but recording contains "
                    f"[0, {recording.n_samples})."
                )

            epoch = recording.data[:, start_index:stop_index]

            if epoch.shape[1] != epoch_length:
                raise RuntimeError(
                    "Extracted epoch has an unexpected number of samples."
                )

            epochs.append(epoch)

        # Preserve a consistent 3D shape, even when there are no events.
        if epochs:
            epoch_data = np.stack(epochs, axis=0)
        else:
            epoch_data = np.empty(
                (
                    0,
                    recording.n_channels,
                    epoch_length,
                ),
                dtype=recording.data.dtype,
            )

        return EpochBatch(
            data=epoch_data,
            sampling_rate_hz=sampling_rate,
            events=recording.events,
            channels=recording.channels,
            times=(start_offset + np.arange(epoch_length, dtype=np.float64)) / sampling_rate,
            signal_unit=recording.signal_unit,
            recording_id=recording.metadata.get("recording_id"),
        )
