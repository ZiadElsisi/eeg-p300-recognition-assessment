"""Shared, validated representation of a continuous EEG recording.

Signal data is stored in volts with shape ``(channels, samples)``. Creating a
Recording does not copy the data: it marks the supplied NumPy array read-only.
Do not change the array through another reference after passing it in.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
import math
from numbers import Real
from types import MappingProxyType
from typing import Any

import numpy as np

from .events import StimulusEvent
from .identifiers import validate_observable_text


class ChannelRole(str, Enum):
    """General purpose channel categories."""

    BRAIN = "brain"
    EYE = "eye"
    OTHER = "other"


@dataclass(frozen=True)
class ChannelInfo:
    """Name, role, and optional unit for one channel."""

    name: str
    role: ChannelRole
    unit: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("channel.name must be a non-empty string")
        if not isinstance(self.role, ChannelRole):
            raise ValueError("channel.role must be a ChannelRole value")
        validate_observable_text(self.name, field="channel.name")
        if self.unit is not None and self.unit != "V":
            raise ValueError("channel.unit must be canonical volts ('V') when specified")


_EVALUATION_FIELDS = {
    "condition",
    "participant_condition",
    "knowledge_status",
    "ground_truth",
    "groundtruth",
    "countermeasure",
    "countermeasure_label",
    "evaluation_label",
}


def _freeze_metadata(value: Any, path: str = "metadata") -> Any:
    """Validate and recursively freeze metadata values before exposing them."""
    if isinstance(value, Mapping):
        frozen: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and key.casefold() in _EVALUATION_FIELDS:
                raise ValueError(f"{path} must not contain evaluation-only field {key!r}")
            if isinstance(key, str):
                validate_observable_text(key, field=f"{path} key")
            frozen[key] = _freeze_metadata(item, f"{path}.{key}")
        return MappingProxyType(frozen)
    if isinstance(value, (list, tuple)):
        return tuple(
            _freeze_metadata(item, f"{path}[{index}]")
            for index, item in enumerate(value)
        )
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_metadata(item, f"{path}[]") for item in value)
    if isinstance(value, str):
        validate_observable_text(value, field=path)
    return value


@dataclass(frozen=True)
class Recording:
    """EEG data and its channel, timing, event, and descriptive metadata.

    ``data`` is a real numeric NumPy array shaped ``(channels, samples)`` and
    measured in volts. The array is not copied; Recording marks it read-only.
    The metadata mapping is also read-only at its top level. Neither should
    contain evaluation-only participant labels or ground truth.
    """

    data: np.ndarray
    sampling_rate_hz: float
    channels: tuple[ChannelInfo, ...]
    events: tuple[StimulusEvent, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._validate_data()
        self._validate_channels()
        self._validate_events()
        self._validate_metadata()

        # Keep the signal zero-copy while preventing accidental direct writes.
        self.data.setflags(write=False)

    def _validate_data(self) -> None:
        if not isinstance(self.data, np.ndarray):
            raise TypeError("data must be a NumPy array")
        if self.data.ndim != 2:
            raise ValueError("data must have exactly two dimensions: (channels, samples)")
        if self.data.shape[0] == 0 or self.data.shape[1] == 0:
            raise ValueError("data must contain at least one channel and one sample")
        if not np.issubdtype(self.data.dtype, np.number) or np.issubdtype(self.data.dtype, np.complexfloating):
            raise TypeError("data must have a real numeric dtype")
        if not np.isfinite(self.data).all():
            raise ValueError("data must contain only finite values")

        rate = self.sampling_rate_hz
        if isinstance(rate, bool) or not isinstance(rate, Real):
            raise ValueError("sampling_rate_hz must be a positive finite number")
        if not math.isfinite(float(rate)) or rate <= 0:
            raise ValueError("sampling_rate_hz must be a positive finite number")

    def _validate_channels(self) -> None:
        if not isinstance(self.channels, tuple) or any(
            not isinstance(channel, ChannelInfo) for channel in self.channels
        ):
            raise TypeError("channels must be a tuple of ChannelInfo values")
        if self.data.shape[0] != len(self.channels):
            raise ValueError("data channel dimension must match the number of channel metadata entries")

        names = [channel.name for channel in self.channels]
        if len(names) != len(set(names)):
            raise ValueError("channel names must be unique")

    def _validate_events(self) -> None:
        if not isinstance(self.events, tuple) or any(
            not isinstance(event, StimulusEvent) for event in self.events
        ):
            raise TypeError("events must be a tuple of StimulusEvent values")
        for event in self.events:
            expected_index = round(event.onset_time_s * float(self.sampling_rate_hz))
            if event.sample_index != expected_index:
                raise ValueError(
                    f"event sample_index {event.sample_index} does not match onset_time_s "
                    f"at sampling_rate_hz (expected {expected_index})"
                )
            if event.sample_index >= self.data.shape[1]:
                last_sample = self.data.shape[1] - 1
                raise ValueError(
                    f"event sample_index {event.sample_index} is outside recording bounds "
                    f"[0, {last_sample}]"
                )

    def _validate_metadata(self) -> None:
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping")
        frozen = _freeze_metadata(self.metadata)
        object.__setattr__(self, "metadata", frozen)

    @property
    def n_channels(self) -> int:
        return self.data.shape[0]

    @property
    def n_samples(self) -> int:
        return self.data.shape[1]

    @property
    def duration_s(self) -> float:
        return self.n_samples / float(self.sampling_rate_hz)

    @property
    def channel_names(self) -> tuple[str, ...]:
        return tuple(channel.name for channel in self.channels)

    @property
    def signal_unit(self) -> str:
        """The canonical signal unit is volts."""
        return "V"
