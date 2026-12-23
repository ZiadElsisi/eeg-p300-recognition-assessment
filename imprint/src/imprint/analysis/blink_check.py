"""Check whether the participant blinks more on Probe than on Irrelevance pictures.

Someone may blink on purpose at the pictures they recognise, to hide the P300.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import fisher_exact

from ..config.settings import BlinkCheckSettings, ImprintConfig
from ..core.events import EventLabel
from ..core.recording import ChannelRole, Recording
from .results import CheckResult, CheckStatus


def check_blinks(recording: Recording, config: ImprintConfig) -> CheckResult:
    """Compare how often blinks happen on Probe and on Irrelevance pictures.

    Pass the original recording, before the eye signal is removed. The status is
    DETECTED when the Probe share is clearly higher, INSUFFICIENT_DATA when the
    pictures cannot be compared, and PASSED otherwise.
    """
    settings = config.blink_check
    missing = [name for name in settings.channels if name not in recording.channel_names]
    if missing:
        return _insufficient(settings, f"The recording has no channel named {', '.join(missing)}.")

    # Step 1: get the eye signal. Step 2: count the pictures with and without a blink.
    eye_signal = _eye_signal(recording, settings)
    counts = {EventLabel.PROBE: [0, 0], EventLabel.IRRELEVANCE: [0, 0]}
    picture_samples = _samples(config.session.picture_duration_ms, recording)
    for event in recording.events:
        picture = eye_signal[event.sample_index:event.sample_index + picture_samples]
        if event.label not in counts or picture.size < picture_samples:
            continue
        counts[event.label][0 if _has_blink(picture, recording, settings) else 1] += 1

    # Step 3: compare Probe with Irrelevance.
    probe, irrelevance = counts[EventLabel.PROBE], counts[EventLabel.IRRELEVANCE]
    if min(sum(probe), sum(irrelevance)) < settings.minimum_trials:
        return _insufficient(
            settings,
            f"Only {sum(probe)} Probe and {sum(irrelevance)} Irrelevance pictures can be used; "
            f"each needs {settings.minimum_trials}.",
        )
    difference = probe[0] / sum(probe) - irrelevance[0] / sum(irrelevance)
    # "greater" asks whether Probe pictures have more blinks, not just a different number.
    p_value = float(fisher_exact([probe, irrelevance], alternative="greater").pvalue)
    detected = (
        difference > settings.share_difference_threshold
        and p_value < settings.significance_level
    )
    return CheckResult(
        passed=not detected,
        measured_value=difference,
        threshold=settings.share_difference_threshold,
        reason=(
            f"Blinks on {probe[0]} of {sum(probe)} Probe and "
            f"{irrelevance[0]} of {sum(irrelevance)} Irrelevance pictures, p = {p_value:.3g}."
        ),
        status=CheckStatus.DETECTED if detected else CheckStatus.PASSED,
    )


def _eye_signal(recording: Recording, settings: BlinkCheckSettings) -> np.ndarray:
    """Return the configured channel, or the first channel minus the second."""
    rows = [recording.channel_names.index(name) for name in settings.channels]
    roles = [recording.channels[row].role for row in rows]
    if roles[0] is not ChannelRole.EYE:
        raise ValueError(f"blink_check.channels: {settings.channels[0]!r} must be an eye channel")
    if ChannelRole.OTHER in roles:
        raise ValueError(f"blink_check.channels: {settings.channels[1]!r} must be an eye or brain channel")
    signals = recording.data[rows].astype(np.float64)
    return signals[0] if len(rows) == 1 else signals[0] - signals[1]


def _has_blink(picture: np.ndarray, recording: Recording, settings: BlinkCheckSettings) -> bool:
    """Look for a large, fast change: the highest minus the lowest value in a moving window."""
    window = min(_samples(settings.window_ms, recording), picture.size)
    last_start = picture.size - window
    starts = [*range(0, last_start, _samples(settings.window_step_ms, recording)), last_start]
    largest_change_uv = max(np.ptp(picture[start:start + window]) for start in starts) * 1e6
    return bool(largest_change_uv > settings.blink_threshold_uv)


def _samples(duration_ms: float, recording: Recording) -> int:
    return max(1, round(duration_ms * recording.sampling_rate_hz / 1000))


def _insufficient(settings: BlinkCheckSettings, reason: str) -> CheckResult:
    return CheckResult(
        passed=False,
        measured_value=None,
        threshold=settings.share_difference_threshold,
        reason=reason,
        status=CheckStatus.INSUFFICIENT_DATA,
    )
