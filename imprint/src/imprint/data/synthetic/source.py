"""Synthetic data-source adapter returning the shared Recording model."""

from __future__ import annotations

from typing import Any

from ...config import load_config
from ...config.settings import ImprintConfig
from ...core.events import StimulusEvent
from ...core.interfaces import DataSource
from ...core.recording import ChannelInfo, ChannelRole, Recording
from .generator import generate_recording


class SyntheticDataSource(DataSource):
    """Generate one synthetic recording from centrally loaded settings.

    Existing background components are retained. This adapter does not create
    trial events, participant conditions, or evaluation truth.
    """

    def __init__(
        self,
        config: ImprintConfig | None = None,
        *,
        events: tuple[StimulusEvent, ...] = (),
        participant_id: str | None = None,
        recording_id: str | None = None,
    ) -> None:
        if config is not None and not isinstance(config, ImprintConfig):
            raise TypeError("config must be an ImprintConfig")
        if participant_id is not None and (not isinstance(participant_id, str) or not participant_id.strip()):
            raise ValueError("participant_id must be a non-empty string when specified")
        if recording_id is not None and (not isinstance(recording_id, str) or not recording_id.strip()):
            raise ValueError("recording_id must be a non-empty string when specified")
        self.config = config or load_config()
        self._events = events
        self._participant_id = participant_id
        self._recording_id = recording_id

    def _channel_metadata(self) -> tuple[ChannelInfo, ...]:
        signal = self.config.signal
        channels = [ChannelInfo(name, ChannelRole.BRAIN, "V") for name in signal.brain_channels]
        eye_names = signal.eye_channels
        if eye_names is None:
            if signal.eye_channel_count != 2:
                raise ValueError(
                    "signal.eye_channels must be configured unless exactly two generic eye channels are planned"
                )
            # These are semantic placeholders, not approved hardware input names.
            eye_names = ("EYE_HORIZONTAL", "EYE_VERTICAL")
        channels.extend(ChannelInfo(name, ChannelRole.EYE, "V") for name in eye_names)
        if len(channels) != signal.total_channel_count:
            raise ValueError("configured channel metadata does not match total_channel_count")
        return tuple(channels)

    def _load(self) -> Recording:
        config = self.config
        data = generate_recording(config)
        metadata: dict[str, Any] = {
            "source_id": "synthetic",
            "generator": "existing synthetic background generator",
            "seed": config.synthetic.seed,
        }
        if self._participant_id is not None:
            metadata["participant_id"] = self._participant_id
        if self._recording_id is not None:
            metadata["recording_id"] = self._recording_id
        if config.signal.eye_channels is None:
            metadata["eye_channel_names_status"] = "generic semantic placeholders; hardware names undecided"
        return Recording(
            data=data,
            sampling_rate_hz=config.signal.sampling_rate,
            channels=self._channel_metadata(),
            events=self._events,
            metadata=metadata,
        )
