"""Moving-window EOG peak-to-peak blink screening.

The rule follows ERP CORE's experimental use of moving-window peak-to-peak
amplitude on the original, uncorrected bipolar VEOG during stimulus display.
Its threshold is a preliminary Imprint starting point, not a validated cutoff.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from numbers import Real

import numpy as np
from numpy.typing import ArrayLike


class BlinkStatus(str, Enum):
    """Classification state for one event-locked EOG epoch."""

    POSITIVE = "blink_positive"
    NEGATIVE = "blink_negative"
    UNUSABLE = "unusable"


@dataclass(frozen=True)
class BlinkEpochDetection:
    """Moving-window result in peak-to-peak microvolts."""

    status: BlinkStatus
    maximum_peak_to_peak_uv: float | None
    windows_evaluated: int
    reason: str | None = None


def _finite_positive(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not np.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number")
    return float(value)


def detect_blink_epoch(
    eog_epoch_volts: ArrayLike,
    *,
    sampling_rate_hz: float,
    epoch_start_ms: float = 0.0,
    test_start_ms: float,
    test_end_ms: float,
    window_duration_ms: float,
    window_step_ms: float,
    threshold_uv: float,
) -> BlinkEpochDetection:
    """Classify an EOG epoch using the largest moving-window peak-to-peak value.

    The test bounds are relative to stimulus onset; ``epoch_start_ms`` locates
    the first waveform sample relative to that onset. A trial is
    positive only when a window is strictly greater than ``threshold_uv``.
    Volt signals are converted to microvolts for comparison. Missing/non-finite
    signal and incomplete test intervals are unusable rather than negative.
    """
    fs = _finite_positive("sampling_rate_hz", sampling_rate_hz)
    threshold = _finite_positive("threshold_uv", threshold_uv)
    duration = _finite_positive("window_duration_ms", window_duration_ms)
    step = _finite_positive("window_step_ms", window_step_ms)
    start = float(test_start_ms) if isinstance(test_start_ms, Real) and not isinstance(test_start_ms, bool) else np.nan
    end = float(test_end_ms) if isinstance(test_end_ms, Real) and not isinstance(test_end_ms, bool) else np.nan
    epoch_start = float(epoch_start_ms) if isinstance(epoch_start_ms, Real) and not isinstance(epoch_start_ms, bool) else np.nan
    if not np.isfinite(start) or not np.isfinite(end) or not np.isfinite(epoch_start) or start >= end:
        raise ValueError("test interval must have finite bounds with start before end")
    if step > duration:
        raise ValueError("window_step_ms must not exceed window_duration_ms")

    signal = np.asarray(eog_epoch_volts)
    if signal.ndim != 1:
        raise ValueError("EOG epoch must be one-dimensional")
    if signal.dtype.kind not in "iuf":
        raise ValueError("EOG epoch must contain real numeric values")
    if signal.size == 0:
        return BlinkEpochDetection(BlinkStatus.UNUSABLE, None, 0, "empty EOG epoch")
    signal = signal.astype(np.float64, copy=False)
    if not np.isfinite(signal).all():
        return BlinkEpochDetection(BlinkStatus.UNUSABLE, None, 0, "non-finite EOG samples")

    start_sample = int(round((start - epoch_start) * fs / 1000.0))
    end_sample = int(round((end - epoch_start) * fs / 1000.0))
    window_samples = max(1, int(round(duration * fs / 1000.0)))
    step_samples = max(1, int(round(step * fs / 1000.0)))
    if start_sample < 0 or end_sample > signal.size:
        return BlinkEpochDetection(BlinkStatus.UNUSABLE, None, 0, "test interval exceeds epoch bounds")
    if end_sample - start_sample < window_samples:
        return BlinkEpochDetection(BlinkStatus.UNUSABLE, None, 0, "test interval is shorter than one window")

    final_start = end_sample - window_samples
    starts = list(range(start_sample, final_start + 1, step_samples))
    if starts[-1] != final_start:
        starts.append(final_start)
    with np.errstate(over="ignore", invalid="ignore"):
        maximum_uv = max(
            float(np.max(signal[index:index + window_samples]) - np.min(signal[index:index + window_samples]))
            for index in starts
        ) * 1e6
    if not np.isfinite(maximum_uv):
        return BlinkEpochDetection(BlinkStatus.UNUSABLE, None, len(starts), "non-finite peak-to-peak value")
    status = BlinkStatus.POSITIVE if maximum_uv > threshold else BlinkStatus.NEGATIVE
    return BlinkEpochDetection(status, maximum_uv, len(starts))
