"""Peak-to-peak epoch rejection using the central Imprint configuration."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from imprint.config.settings import ImprintConfig
from imprint.core import ChannelRole, StimulusEvent
from imprint.processing.epoching import EpochBatch


@dataclass(frozen=True)
class RejectedEpoch:
    """Identity and measurements for one epoch removed as an artifact."""

    epoch_index: int
    event: StimulusEvent
    peak_to_peak_uv: float
    rejected_channels: tuple[str, ...]


@dataclass(frozen=True)
class ArtifactRejectionResult:
    """Accepted epochs plus an auditable record of rejected epochs."""

    accepted: EpochBatch
    rejected: tuple[RejectedEpoch, ...]
    total_epochs: int
    threshold_uv: float
    inconclusive_on_poor_recording: bool

    @property
    def accepted_count(self) -> int:
        return self.accepted.n_epochs

    @property
    def rejected_count(self) -> int:
        return len(self.rejected)

    @property
    def rejected_fraction(self) -> float:
        return self.rejected_count / self.total_epochs if self.total_epochs else 0.0

    @property
    def poor_recording(self) -> bool:
        """A recording is poor only when no epoch survives rejection.

        No rejection-rate cutoff is configured in Imprint, so this contract
        avoids inventing one. The caller may use the configured policy to
        make an all-rejected recording inconclusive.
        """
        return self.total_epochs > 0 and self.accepted_count == 0

    @property
    def inconclusive_required(self) -> bool:
        return self.poor_recording and self.inconclusive_on_poor_recording


class ArtifactRejection:
    """Reject an epoch when any configured channel exceeds peak-to-peak.

    The threshold is configured in microvolts; EEG samples are volts. By
    default only brain channels are screened. If the config disables that
    restriction, all channels (including eye channels) are screened.
    Rejection occurs before baseline correction and P300 measurement.
    """

    def __init__(self, config: ImprintConfig) -> None:
        if not isinstance(config, ImprintConfig):
            raise TypeError("config must be a validated ImprintConfig")
        self.config = config

    def transform(self, epochs: EpochBatch) -> ArtifactRejectionResult:
        """Return kept epochs and one rejection record per discarded epoch."""
        if not isinstance(epochs, EpochBatch):
            raise TypeError("epochs must be an EpochBatch")
        if epochs.signal_unit != "V":
            raise ValueError("epochs.signal_unit must be canonical volts ('V')")
        if len(epochs.channels) != epochs.n_channels:
            raise ValueError("channel metadata count must match epoch channel dimension")

        settings = self.config.artifact_rejection
        if settings.apply_to_brain_channels:
            channel_indices = [
                index
                for index, channel in enumerate(epochs.channels)
                if channel.role is ChannelRole.BRAIN
            ]
        else:
            channel_indices = list(range(epochs.n_channels))
        if not channel_indices:
            raise ValueError("artifact rejection selected no channels to screen")

        threshold_uv = float(settings.peak_to_peak_threshold_uv)
        threshold_v = threshold_uv * 1e-6
        # Peak-to-peak values are computed independently for each epoch/channel.
        channel_ptp_v = np.ptp(
            epochs.data[:, channel_indices, :].astype(np.float64, copy=False),
            axis=2,
        )
        bad_channel_mask = channel_ptp_v > threshold_v
        rejected_indices = np.flatnonzero(np.any(bad_channel_mask, axis=1))
        rejected_index_set = set(int(index) for index in rejected_indices)
        kept_indices = [
            index for index in range(epochs.n_epochs)
            if index not in rejected_index_set
        ]

        records: list[RejectedEpoch] = []
        channel_names = [epochs.channels[index].name for index in channel_indices]
        for epoch_index in rejected_indices:
            local_index = int(epoch_index)
            bad_local_channels = np.flatnonzero(bad_channel_mask[local_index])
            bad_channels = tuple(channel_names[int(index)] for index in bad_local_channels)
            maximum_ptp_uv = float(np.max(channel_ptp_v[local_index]) * 1e6)
            records.append(RejectedEpoch(
                epoch_index=local_index,
                event=epochs.events[local_index],
                peak_to_peak_uv=maximum_ptp_uv,
                rejected_channels=bad_channels,
            ))

        accepted = EpochBatch(
            data=epochs.data[kept_indices],
            sampling_rate_hz=epochs.sampling_rate_hz,
            events=tuple(epochs.events[index] for index in kept_indices),
            channels=epochs.channels,
            times=epochs.times,
            signal_unit=epochs.signal_unit,
            recording_id=epochs.recording_id,
        )
        return ArtifactRejectionResult(
            accepted=accepted,
            rejected=tuple(records),
            total_epochs=epochs.n_epochs,
            threshold_uv=threshold_uv,
            inconclusive_on_poor_recording=settings.inconclusive_on_poor_recording,
        )


__all__ = ["ArtifactRejection", "ArtifactRejectionResult", "RejectedEpoch"]
