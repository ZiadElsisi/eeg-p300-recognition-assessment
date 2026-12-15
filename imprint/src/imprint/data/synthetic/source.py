"""Synthetic data-source adapter returning the shared Recording model."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ...config import load_config
from ...config.settings import ImprintConfig
from ...core.events import StimulusEvent
from ...core.interfaces import DataSource
from ...core.identifiers import validate_observable_text
from ...core.recording import ChannelInfo, ChannelRole, Recording
from .generator import generate_recording
from .p300_generation import P300ResponseProfile
from .randomness import RNGPlan, validate_seed
from .schedule import required_recording_duration_s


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
        seed: int | None = None,
        p300_profile: P300ResponseProfile | None = None,
    ) -> None:
        if config is not None and not isinstance(config, ImprintConfig):
            raise TypeError("config must be an ImprintConfig")
        if participant_id is not None and (not isinstance(participant_id, str) or not participant_id.strip()):
            raise ValueError("participant_id must be a non-empty string when specified")
        if participant_id is not None:
            validate_observable_text(participant_id, field="participant_id")
        if recording_id is not None and (not isinstance(recording_id, str) or not recording_id.strip()):
            raise ValueError("recording_id must be a non-empty string when specified")
        if recording_id is not None:
            validate_observable_text(recording_id, field="recording_id")
        self.config = config or load_config()
        if p300_profile is not None and not isinstance(p300_profile, P300ResponseProfile):
            raise TypeError("p300_profile must be a P300ResponseProfile or None")
        self.seed = validate_seed(self.config.synthetic.seed if seed is None else seed)
        if not isinstance(events, tuple) or any(not isinstance(event, StimulusEvent) for event in events):
            raise TypeError("events must be a tuple of StimulusEvent values")
        self._events = events
        self._participant_id = participant_id
        self._recording_id = recording_id
        self._p300_profile = p300_profile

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
        channels = self._channel_metadata()
        duration_s = None
        if self._events:
            sampling_rate = config.signal.sampling_rate
            for event in self._events:
                expected_index = round(event.onset_time_s * sampling_rate)
                if event.sample_index != expected_index:
                    raise ValueError(
                        f"event {event.trial_id!r} sample_index does not match onset_time_s and sampling rate"
                    )
            duration_s = required_recording_duration_s(
                self._events, config, include_p300=self._p300_profile is not None
            )
        data = generate_recording(
            config,
            seed=self.seed,
            participant_id=self._participant_id,
            events=self._events,
            channels=channels,
            p300_profile=self._p300_profile,
            duration_s=duration_s,
        )
        effective_config = config.to_dict()
        effective_config["synthetic"]["seed"] = self.seed
        effective_config["reproducibility"]["default_seed"] = self.seed
        config_json = json.dumps(effective_config, sort_keys=True, separators=(",", ":"))
        provenance = RNGPlan(self.seed, self._participant_id).provenance()
        if config.signal.eye_channels is None or "EYE_VERTICAL" in config.signal.eye_channels:
            eog_blink_channel_names = ("EYE_VERTICAL",)
        else:
            # Custom eye names do not specify which trace is vertical. Leave
            # the montage unresolved unless blink_correction names it.
            eog_blink_channel_names = None
        metadata: dict[str, Any] = {
            "source_id": "synthetic",
            "generator": "synthetic EEG generator",
            "signal": {"eog_blink_channel_names": eog_blink_channel_names},
            "recording_duration_s": data.shape[1] / float(config.signal.sampling_rate),
            "recording_n_samples": data.shape[1],
            "recording_duration_source": "event_schedule" if self._events else "standalone_config",
            "seed": self.seed,
            "rng_strategy": provenance["strategy"],
            "rng_bit_generator": provenance["bit_generator"],
            "rng_streams_json": json.dumps(provenance, sort_keys=True, separators=(",", ":")),
            "effective_config_sha256": hashlib.sha256(config_json.encode("utf-8")).hexdigest(),
            "effective_config_json": config_json,
            "synthetic_p300_enabled": self._p300_profile is not None,
        }
        if self._p300_profile is not None:
            profile_json = json.dumps(self._p300_profile.to_dict(), sort_keys=True, separators=(",", ":"))
            metadata["synthetic_p300_profile_sha256"] = hashlib.sha256(profile_json.encode("utf-8")).hexdigest()
        if self._participant_id is not None:
            metadata["participant_id"] = self._participant_id
        if self._recording_id is not None:
            metadata["recording_id"] = self._recording_id
        if config.signal.eye_channels is None:
            metadata["eye_channel_names_status"] = "generic semantic placeholders; hardware names undecided"
        return Recording(
            data=data,
            sampling_rate_hz=config.signal.sampling_rate,
            channels=channels,
            events=self._events,
            metadata=metadata,
        )
