"""Provisional event-locked synthetic P300 waveforms.

The model is a positive Gaussian pulse in volts. It is a controllable test
signal, not a physiologically validated ERP model.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from numbers import Integral, Real
from typing import Any

import numpy as np

from ...config.settings import SyntheticP300Settings
from ...core.events import EventLabel, StimulusEvent
from ...core.recording import ChannelInfo, ChannelRole

UV_TO_V = 1e-6
GAUSSIAN_SUPPORT_SIGMAS = 4.0
LATENCY_JITTER_LIMIT_SD = 3.0

def _is_finite_non_negative(value) -> bool:
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    return math.isfinite(float(value)) and value >= 0


def response_support_duration_s(settings: SyntheticP300Settings) -> float:
    """Finite post-onset P300 support, including bounded latency jitter.

    The Gaussian is explicitly defined to end four width standard deviations
    after its peak. Latency jitter is clipped to three configured SDs so this
    support is finite and can be included in schedule-derived recording length.
    """
    if not isinstance(settings, SyntheticP300Settings):
        raise TypeError("settings must be SyntheticP300Settings")
    # Use the slowest allowed peak plus the post-peak Gaussian tail. The
    # recording scheduler uses this bound to keep the final response in range.
    return (
        settings.peak_latency_ms
        + GAUSSIAN_SUPPORT_SIGMAS * settings.width_ms
        + LATENCY_JITTER_LIMIT_SD * settings.trial_latency_sd_ms
    ) / 1000.0


@dataclass(frozen=True)
class P300ResponseProfile:
    """Numeric response amplitudes passed from evaluation to signal generation.

    The profile contains amplitudes by stimulus type, not participant-condition
    labels, so the waveform generator cannot inspect evaluation ground truth.
    """

    probe_amplitude_uv: float
    irrelevance_amplitude_uv: float
    target_amplitude_uv: float
    selected_irrelevance_count: int = 0
    selected_irrelevance_amplitude_uv: float | None = None ## Adding complexity by selecting some irrelevance and give them higher weightAdding complexity by selecting some irrelevance and give them higher weight

    def __post_init__(self) -> None:
        # Amplitudes are specified in microvolts in config/profile objects and
        # converted to the Recording unit (volts) only when the waveform is made.
        for name in ("probe_amplitude_uv", "irrelevance_amplitude_uv", "target_amplitude_uv"):
            value = getattr(self, name)
            if not _is_finite_non_negative(value):
                raise ValueError(f"{name} must be a finite non-negative amplitude in microvolts")
        if isinstance(self.selected_irrelevance_count, bool) or not isinstance(
            self.selected_irrelevance_count, Integral
        ) or self.selected_irrelevance_count < 0:
            raise ValueError("selected_irrelevance_count must be a non-negative integer")
        if self.selected_irrelevance_amplitude_uv is not None:
            value = self.selected_irrelevance_amplitude_uv
            if not _is_finite_non_negative(value):
                raise ValueError("selected_irrelevance_amplitude_uv must be finite and non-negative")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def generate_p300_component(
    *,
    n_samples: int,
    sampling_rate_hz: float,
    channels: tuple[ChannelInfo, ...],
    events: tuple[StimulusEvent, ...],
    primary_channel: str,
    settings: SyntheticP300Settings,
    profile: P300ResponseProfile,
    rng: np.random.Generator,
) -> np.ndarray:
    """Return event-related P300 data shaped ``(channels, samples)`` in volts.

    Each stimulus contributes a positive Gaussian response beginning at its
    ``sample_index``. Responses from overlapping trials are added together.
    The caller supplies the RNG so this component uses its own reproducible
    stream, independent of background EEG generation.
    """
    def _ValidateInputs ():  ## Function Responsible For Doing Al necessary Checks and Encapulate it
        if isinstance(n_samples, bool) or not isinstance(n_samples, Integral) or n_samples < 1:
            raise ValueError("n_samples must be a positive integer")
        if isinstance(sampling_rate_hz, bool) or not isinstance(sampling_rate_hz, Real) or not math.isfinite(float(sampling_rate_hz)) or sampling_rate_hz <= 0:
            raise ValueError("sampling_rate_hz must be a positive finite number")
        if not isinstance(settings, SyntheticP300Settings):
            raise TypeError("settings must be SyntheticP300Settings")
        if not isinstance(profile, P300ResponseProfile):
            raise TypeError("profile must be P300ResponseProfile")
        if not isinstance(rng, np.random.Generator):
            raise TypeError("rng must be a numpy.random.Generator")
        if not isinstance(channels, tuple) or any(not isinstance(channel, ChannelInfo) for channel in channels):
            raise TypeError("channels must be a tuple of ChannelInfo values")
        # Map gains by channel name rather than tuple position so reordering the
        # channel metadata cannot move the modeled P300 topography.
        channel_names = tuple(channel.name for channel in channels)
        if len(set(channel_names)) != len(channel_names):
            raise ValueError("channel names must be unique")
        channel_lookup = {name: index for index, name in enumerate(channel_names)}
        if primary_channel not in channel_lookup:
            raise ValueError(f"required P300 channel {primary_channel!r} is missing")
        if channels[channel_lookup[primary_channel]].role is not ChannelRole.BRAIN:
            raise ValueError("primary P300 channel must have the brain role")
        gains = dict(settings.channel_gains)
        for channel in channels:
            if channel.role is ChannelRole.EYE and channel.name in gains and gains[channel.name] != 0:
                raise ValueError("eye channels must not receive synthetic neural P300 gain")
            if channel.role is ChannelRole.BRAIN and channel.name not in gains:
                raise ValueError(f"missing synthetic P300 gain for brain channel {channel.name!r}")
        if not isinstance(events, tuple) or any(not isinstance(event, StimulusEvent) for event in events):
            raise TypeError("events must be a tuple of StimulusEvent values")
        for event in events:
            if event.sample_index >= n_samples:
                raise ValueError(f"event sample_index {event.sample_index} is outside recording bounds [0, {n_samples - 1}]")

    _ValidateInputs()

    gains = dict(settings.channel_gains)
    output = np.zeros((len(channels), int(n_samples)), dtype=np.float64) ## Creates empty Numpy array
    if not events:
        return output

    # The profile may designate a fixed number of Irrelevance trials as
    # Probe-like. Select without replacement, using only this component's RNG.
    irrelevance_indices = [i for i, event in enumerate(events) if event.label is EventLabel.IRRELEVANCE]
    selected_count = min(int(profile.selected_irrelevance_count), len(irrelevance_indices))
    selected_irrelevance: set[int] = set()
    if selected_count:
        chosen = rng.choice(irrelevance_indices, size=selected_count, replace=False)
        selected_irrelevance = {int(index) for index in chosen}

    # `width_ms` is treated as the Gaussian standard deviation (sigma), while
    # `peak_latency_ms` is measured from stimulus onset.
    fs = float(sampling_rate_hz)
    mu_seconds = settings.peak_latency_ms / 1000.0
    sigma_seconds = settings.width_ms / 1000.0
    for event_index, event in enumerate(events):
        # Select response strength from the stimulus category. These event
        # labels are observable trial labels; participant condition is absent.
        if event.label is EventLabel.PROBE:
            amplitude_uv = profile.probe_amplitude_uv
        elif event.label is EventLabel.IRRELEVANCE:
            amplitude_uv = profile.irrelevance_amplitude_uv
            if event_index in selected_irrelevance and profile.selected_irrelevance_amplitude_uv is not None:
                amplitude_uv = profile.selected_irrelevance_amplitude_uv
        else:
            amplitude_uv = profile.target_amplitude_uv

        # Trial variation is centered on the profile amplitude. Clamp sampled
        # amplitudes at zero because this model only generates positive peaks.
        if settings.trial_amplitude_sd_uv:
            amplitude_uv = max(0.0, float(rng.normal(amplitude_uv, settings.trial_amplitude_sd_uv)))
        latency_seconds = mu_seconds
        if settings.trial_latency_sd_ms:
            latency_sd_seconds = settings.trial_latency_sd_ms / 1000.0
            latency_jitter = float(rng.normal(0.0, latency_sd_seconds))
            latency_jitter = float(np.clip(
                latency_jitter,
                -LATENCY_JITTER_LIMIT_SD * latency_sd_seconds,
                LATENCY_JITTER_LIMIT_SD * latency_sd_seconds,
            ))
            latency_seconds = max(0.0, mu_seconds + latency_jitter)

        # Standalone component calls may use a deliberately short buffer; full
        # experiment generation budgets this complete support before allocation.
        # Convert the bounded response endpoint to a half-open sample count.
        # Full experiment sources allocate enough samples for this entire span;
        # the min also makes direct component calls safe with shorter test buffers.
        start = event.sample_index
        response_end_s = latency_seconds + GAUSSIAN_SUPPORT_SIGMAS * sigma_seconds
        # Finite support is half-open [onset, onset + support); samples at or
        # beyond the configured four-sigma tail are intentionally zero.
        response_sample_count = max(1, math.ceil(response_end_s * fs))
        relative_samples = np.arange(min(n_samples - start, response_sample_count), dtype=np.float64)
        relative_time = relative_samples / fs
        # Gaussian: A * exp(-(t - peak_latency)^2 / (2 * sigma^2)).
        # The sample clock starts at the event's sample, not at onset_time_s,
        # matching the event alignment contract used by downstream processing.
        waveform = (amplitude_uv * UV_TO_V) * np.exp(
            -((relative_time - latency_seconds) ** 2) / (2.0 * sigma_seconds**2)
        )
        # Add this event to every brain channel with its configured relative
        # gain. Eye channels are intentionally left for a future artifact model.
        for channel_index, channel in enumerate(channels):
            if channel.role is ChannelRole.BRAIN:
                stop = start + len(waveform)
                output[channel_index, start:stop] += waveform * gains[channel.name]
    return output
