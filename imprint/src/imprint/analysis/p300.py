"""Deterministic P300 mean-amplitude measurements from preprocessed epochs."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from imprint.config.settings import ImprintConfig
from imprint.core import ChannelInfo, ChannelRole, EventLabel, StimulusEvent


class ProcessedEpochs(Protocol):
    """ A BluePrint For the Analysis Module to Define exactly what to expect from the Processing Module.

    Epoch data is shaped ``(epochs, channels, times)`` and measured in volts.
    This protocol allows processing implementations to provide their own
    concrete container without coupling analysis to a data source.
    """

    data: NDArray[np.generic]
    sampling_rate_hz: float
    channels: tuple[ChannelInfo, ...]
    events: tuple[StimulusEvent, ...]
    times: NDArray[np.floating]
    signal_unit: str


@dataclass(frozen=True)
class P300Measurement:
    """One epoch's mean P300 amplitude and source event metadata."""

    participant_id: str
    trial_id: str
    stimulus_id: str
    block_id: str
    event_type: EventLabel
    event_sample_index: int
    epoch_index: int
    channel: str
    window_start_s: float
    window_end_s: float
    sample_count: int
    p300_amplitude_v: float
    recording_id: str | None = None


@dataclass(frozen=True)
class P300Exclusion:
    """An epoch excluded from measurement with its original identity."""

    participant_id: str
    trial_id: str
    stimulus_id: str
    block_id: str
    event_type: EventLabel
    event_sample_index: int
    epoch_index: int
    reason: str
    recording_id: str | None = None


@dataclass(frozen=True)
class P300MeasurementSet:
    """Measurements and exclusions, accounting for every input epoch once."""

    measurements: tuple[P300Measurement, ...]
    exclusions: tuple[P300Exclusion, ...]


class P300InputError(ValueError):
    """Raised when the epoch batch violates the P300 input contract."""


def _validate_epochs(epochs: ProcessedEpochs) -> None:
    data = epochs.data
    times = epochs.times
    if not isinstance(data, np.ndarray) or data.ndim != 3:
        raise P300InputError("epochs.data must be a NumPy array shaped (epochs, channels, times)")
    if any(size == 0 for size in data.shape):
        raise P300InputError("epochs.data dimensions must all be non-empty")
    if not np.issubdtype(data.dtype, np.number) or np.issubdtype(data.dtype, np.complexfloating):
        raise TypeError("epochs.data must have a real numeric dtype")
    if not isinstance(times, np.ndarray) or times.ndim != 1:
        raise P300InputError("epochs.times must be a one-dimensional NumPy array")
    if len(times) != data.shape[2]:
        raise P300InputError("epochs.times length must match the data time dimension")
    if not np.issubdtype(times.dtype, np.number) or np.issubdtype(times.dtype, np.complexfloating):
        raise TypeError("epochs.times must be real numeric values")
    if not np.isfinite(times).all():
        raise P300InputError("epochs.times must contain only finite values")
    if np.any(np.diff(times) <= 0):
        raise P300InputError("epochs.times must be strictly increasing")
    if times[0] > 0 or times[-1] < 0:
        raise P300InputError("epochs.times must use stimulus onset as time zero")

    rate = epochs.sampling_rate_hz
    if isinstance(rate, bool) or not isinstance(rate, (int, float, np.number)) or not math.isfinite(float(rate)) or rate <= 0:
        raise P300InputError("epochs.sampling_rate_hz must be a positive finite number")
    rate = float(rate)
    tolerance = max(1e-10, 1e-6 / rate)
    if len(times) > 1 and not np.allclose(np.diff(times), 1.0 / rate, rtol=1e-6, atol=tolerance):
        raise P300InputError("epochs.times spacing is inconsistent with sampling_rate_hz")
    if epochs.signal_unit != "V":
        raise P300InputError("epochs.signal_unit must be canonical volts ('V')")
    if not isinstance(epochs.channels, tuple) or any(not isinstance(item, ChannelInfo) for item in epochs.channels):
        raise P300InputError("epochs.channels must be a tuple of ChannelInfo values")
    if len(epochs.channels) != data.shape[1]:
        raise P300InputError("channel metadata count must match the data channel dimension")
    if not isinstance(epochs.events, tuple) or len(epochs.events) != data.shape[0]:
        raise P300InputError("epochs.events must contain exactly one event per epoch")
    if any(not isinstance(event, StimulusEvent) for event in epochs.events):
        raise P300InputError("epochs.events must contain StimulusEvent values")

    recording_id = getattr(epochs, "recording_id", None)  ## Checks on the recording ic
    if recording_id is not None and (not isinstance(recording_id, str) or not recording_id.strip()):
        raise P300InputError("recording_id must be a non-empty string when provided")


def measure_p300(epochs: ProcessedEpochs, config: ImprintConfig) -> P300MeasurementSet:
    """Measure configured-channel mean amplitude within the configured window.

    The interval is half-open ``[start, end)``. Values remain in volts; the
    function performs no magnitude-based or implicit unit conversion.
    """
    _validate_epochs(epochs) ## Run all required Validations
    sampling_rate = epochs.sampling_rate_hz

    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")

    channel_name = config.p300.channel
    matching = [index for index, channel in enumerate(epochs.channels) if channel.name == channel_name] ## Match the index of the required Configuration channel
                                                                                                            # in The epoch channels
    if len(matching) != 1: ## Check that there is only one channel with the same name
        raise P300InputError(f"configured P300 channel {channel_name!r} must occur exactly once")
    channel_index = matching[0]
    if epochs.channels[channel_index].role is not ChannelRole.BRAIN: ## Check That The chanel is an actual Brain Channel
        raise P300InputError(f"configured P300 channel {channel_name!r} must have the brain role")


    start_s = config.p300.measurement_start_ms / 1000.0
    end_s = config.p300.measurement_end_ms / 1000.0
    times = epochs.times
    sample_period = 1.0 / sampling_rate
    coverage_tolerance = max(1e-10, 1e-6 / sampling_rate)

    if (times[0] > start_s + coverage_tolerance
            or (times[-1] + sample_period) < (end_s - coverage_tolerance) ): ## Check if the windows actually exist inside the epoch duration
        raise P300InputError("configured P300 measurement window lies outside epoch time coverage")
    selected = (times >= start_s) & (times < end_s) ## Checks if there are actually samples there
    if not selected.any():
        raise P300InputError("configured P300 measurement window contains no epoch samples")

    measurements: list[P300Measurement] = []
    exclusions: list[P300Exclusion] = []
    for epoch_index, event in enumerate(epochs.events):
        values = epochs.data[epoch_index, channel_index, selected]
        reason = None
        if not np.isfinite(values).all():
            reason = "non_finite_measurement_window_data"
        else:
            amplitude = float(np.mean(values, dtype=np.float64))
            if not math.isfinite(amplitude):
                reason = "non_finite_mean_amplitude"

        if reason is not None:
            exclusions.append(P300Exclusion(
                participant_id=event.participant_id,
                trial_id=event.trial_id,
                stimulus_id=event.stimulus_id,
                block_id=event.block_id,
                event_type=event.label,
                event_sample_index=event.sample_index,
                epoch_index=epoch_index,
                reason=reason,
                recording_id=epochs.recording_id,
            ))
            continue
        measurements.append(P300Measurement(
            participant_id=event.participant_id,
            trial_id=event.trial_id,
            stimulus_id=event.stimulus_id,
            block_id=event.block_id,
            event_type=event.label,
            event_sample_index=event.sample_index,
            epoch_index=epoch_index,
            channel=channel_name,
            window_start_s=start_s,
            window_end_s=end_s,
            sample_count=int(selected.sum()),
            p300_amplitude_v=amplitude,
            recording_id=epochs.recording_id,
        ))
    return P300MeasurementSet(tuple(measurements), tuple(exclusions))
