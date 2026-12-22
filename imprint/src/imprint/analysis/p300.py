"""Deterministic P300 mean-amplitude measurements from preprocessed epochs."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from imprint.config.settings import ImprintConfig
from imprint.core import ChannelInfo, ChannelRole, EventLabel, StimulusEvent
from processing import EpochBatch

## DATA OBJECTS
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

## ERROR CLASS
class P300InputError(ValueError):
    """Raised when the epoch batch violates the P300 input contract."""

## VALIDATIONS
def _validate_epochs(epochs: EpochBatch) -> None:
    """
    Validate the passed EPOCH BATCH.
    **
    input: EpochBatch
    output: None "raises errors"
    **
    this method validate epochs':
    1.DATA
    - checks that it's a 3-dimensional numpy array -->(epochs, channels, samples).
    - checks that none of the 3 dimensions is zero "empty".
    - checks that the data numpy array contains only finite numerical values.
    2.EVENTS        ==      EPOCHS
    - checks that the events attribute matches the data epochs dimension in size. "one event per epoch"
    - checks that events is a tuple of StimulusEvent values.
    3.CHANNELS
    - checks that channels is a tuple of ChannelInfo values
    - checks that the channels attribute matches the data channel dimension in size.
    4.TIME AXIS     ==      SAMPLES
    - checks that the time axis is 1 dimensional numpy array.
    - checks that the time axis attribute match the data time dimension in size.
    - check that the time numpy array contains only finite numerical values.
    - check that the time axis is increasing with starting value<onset time and ending value>onset time.
    5. SAMPLING RATE
    - check that the actual time between samples matches the expected time (1/fs) with some tolerance.
    6. UNIT
    - checks that the samples are measured in volts.
    7. RECORDING ID
    - checks that the recording id is a nonempty string if supplied.
    """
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
        # a stimulus onset must be time 0.
        # since we take (epoch time) around the stimulus onset "before and after"
        # then the beginning - time[0] - must be smaller than or equal 0 "can't be after the stimulus onset '0' "
        # and the last time - time[-1] - must be greater than 0 "can't be smaller than the stimulus onset".
        raise P300InputError("epochs.times must use stimulus onset as time zero")

    rate = epochs.sampling_rate_hz
    if not isinstance(rate,np.number) or not math.isfinite(float(rate)) or rate <= 0:
        raise P300InputError("epochs.sampling_rate_hz must be a positive finite number")
    rate = float(rate) # Converts rate into a floating-point number because we are going to use it in calculations.
    tolerance = max(1e-10, 1e-6 / rate) # 1e-10 is a minimum allowed tolerance, even if the rate created a smaller tolerance we won't take it so that the comparison doesn't become extremely strict.
    if len(times) > 1 and not np.allclose(np.diff(times), 1.0 / rate, rtol=1e-6, atol=tolerance):
        # len(times) > 1 : we make sure that there are more than 1 sample
        # np.allclose(np.diff(times), 1.0 / rate, rtol=1e-6, atol=tolerance) : verify that the ACTUAL difference between each two consecutive samples matches the EXPECTED difference between samples (1/fs) --> return True if all passed otherwise False
        # allowing some tolerance because computer may tweak the value of a floating point number a little.
        # the tolerance rtol --> relative tolerance to the sampling freq atol--> absolute tolerance
        raise P300InputError("epochs.times spacing is inconsistent with sampling_rate_hz")
    if epochs.signal_unit != "V":
        raise P300InputError("epochs.signal_unit must be canonical volts ('V')")
    if not isinstance(epochs.channels, tuple) or any(not isinstance(item, ChannelInfo) for item in epochs.channels):
        raise P300InputError("epochs.channels must be a tuple of ChannelInfo values")
    if len(epochs.channels) != data.shape[1]:
        raise P300InputError("channel metadata count must match the data channel dimension")
    if not isinstance(epochs.events, tuple) or len(epochs.events) != data.shape[0]:
        raise P300InputError("epochs.events must contain exactly one event per epoch")
    if not isinstance(epochs.events, tuple) or any(not isinstance(event, StimulusEvent) for event in epochs.events):
        raise P300InputError("epochs.events must be a tuple of StimulusEvent values")

    recording_id = getattr(epochs, "recording_id", None)  # get the recording attribute but only if it's there otherwise return null
    if recording_id is not None and (not isinstance(recording_id, str) or not recording_id.strip()):
        raise P300InputError("recording_id must be a non-empty string when provided")

## P300 AMPLITUDE MEASUREMENT
def measure_p300(epochs: EpochBatch, config: ImprintConfig) -> P300MeasurementSet:
    """Measure configured-channel mean amplitude within the configured window.
    NOTES:
    - The interval is half-open ``[start, end)``.
    - Values remain in volts; the function performs no magnitude-based or implicit unit conversion.
    """

    # validate inputs types
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")
    if not isinstance(epochs, EpochBatch):
        raise TypeError("epochs must be a EpochBatch")

    # Run all required Validations on the epochs batch passed.
    _validate_epochs(epochs)

    # GET THE NEEDED DATA for window extraction and mean calculation.
    sampling_rate = epochs.sampling_rate_hz
    start_sec = config.p300.measurement_start_ms / 1000.0 # get the window starting time in seconds
    end_sec = config.p300.measurement_end_ms / 1000.0 # get the window ending time in seconds
    times = epochs.times # get the time axis of each epoch
    sample_period = 1.0 / sampling_rate
    coverage_tolerance = max(1e-10, 1e-6 / sampling_rate)

    # find the index of the required channel "the one which we will be extracting the p300 measurement from".
    channel_name = config.p300.channel
    matching = []
    for index, channel in enumerate(epochs.channels):
        if channel.name == channel_name:
            matching.append(index)

    # VALIDATIONS
    ## validations on the configured channel
    if len(matching) != 1: ## Check that there is only one channel with the same name
        raise P300InputError(f"configured P300 channel {channel_name!r} must occur exactly once")
    channel_index = matching[0]
    if epochs.channels[channel_index].role is not ChannelRole.BRAIN: ## Check That The chanel is an actual Brain Channel
        raise P300InputError(f"configured P300 channel {channel_name!r} must have the brain role")
    ## validations on the time window required
    if (times[0] > start_sec + coverage_tolerance
            or (times[-1] + sample_period) < (end_sec - coverage_tolerance) ): ## Check if the windows actually exist inside the epoch duration
        raise P300InputError("configured P300 measurement window lies outside epoch time coverage")

    selected = (times >= start_sec) & (times < end_sec) ## Checks if there are actually samples there
    if not selected.any():
        raise P300InputError("configured P300 measurement window is not contained within epoch time coverage")

    # EXTRACTING P300 MEASURE
    measurements: list[P300Measurement] = []
    exclusions: list[P300Exclusion] = []
    # for each epoch 'event' either we consider it as valid and append to measurements or declare as invalid and exclude that epoch.
    for epoch_index, event in enumerate(epochs.events): # loop through all events, get the index of each "which is the corresponding epoch index"
        values = epochs.data[epoch_index, channel_index, selected] # access each epoch's required channel and extract the time interval values we want.
        reason = None
        if not np.isfinite(values).all():
            reason = "non_finite_measurement_window_data"
        else:
            amplitude = float(np.mean(values, dtype=np.float64)) # find the mean of the extracted values in the specified window.
            if not math.isfinite(amplitude):
                reason = "non_finite_mean_amplitude"

        if reason is not None: # declare as invalid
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
        measurements.append(P300Measurement( # consider it valid
            participant_id=event.participant_id,
            trial_id=event.trial_id,
            stimulus_id=event.stimulus_id,
            block_id=event.block_id,
            event_type=event.label,
            event_sample_index=event.sample_index,
            epoch_index=epoch_index,
            channel=channel_name,
            window_start_s=start_sec,
            window_end_s=end_sec,
            sample_count=int(selected.sum()),
            p300_amplitude_v=amplitude,
            recording_id=epochs.recording_id,
        ))
    return P300MeasurementSet(tuple(measurements), tuple(exclusions))
