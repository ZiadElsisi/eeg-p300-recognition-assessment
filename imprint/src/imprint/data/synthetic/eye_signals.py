"""Simulated blinks and sideways eye movements.

Blinks appear in the vertical eye channel and eye movements in the horizontal one.
A small share of both also reaches the brain channels, as in real recordings.
The model is provisional; the settings are in [synthetic_eye].
"""

from __future__ import annotations

import numpy as np

from ...config.settings import SyntheticEyeSettings
from ...core.events import EventLabel, StimulusEvent
from ...core.recording import ChannelInfo, ChannelRole

UV_TO_V = 1e-6


def generate_eye_signals(
    *,
    n_samples: int,
    sampling_rate_hz: float,
    channels: tuple[ChannelInfo, ...],
    events: tuple[StimulusEvent, ...],
    settings: SyntheticEyeSettings,
    rng: np.random.Generator,
    extra_probe_blink_chance: float = 0.0,
) -> np.ndarray:
    """Return the eye signals of one session, shaped (channels, samples), in volts.

    The first eye channel is horizontal and the second is vertical.
    extra_probe_blink_chance is the chance of an extra blink after each Probe picture.
    """
    eye_rows = [row for row, channel in enumerate(channels) if channel.role is ChannelRole.EYE]
    if len(eye_rows) != 2:
        raise ValueError("simulated eye signals need two eye channels: horizontal, then vertical")

    blinks = _ordinary_blinks(n_samples, sampling_rate_hz, events, settings, rng)
    movements = _eye_movements(n_samples, sampling_rate_hz, settings, rng)
    extra_blinks = _probe_blinks(n_samples, sampling_rate_hz, events, extra_probe_blink_chance, settings, rng)
    # Two blinks at the same moment do not add up: the eye is already closed.
    blinks = np.maximum(blinks, extra_blinks)

    output = np.zeros((len(channels), n_samples))
    output[eye_rows[0]] = movements
    output[eye_rows[1]] = blinks

    # Example: a 200 uV blink with a share of 0.05 adds 10 uV to Pz.
    blink_shares = dict(settings.blink_shares)
    movement_shares = dict(settings.eye_movement_shares)
    for row, channel in enumerate(channels):
        if channel.role is ChannelRole.BRAIN:
            output[row] = blink_shares[channel.name] * blinks + movement_shares[channel.name] * movements
    return output


def _ordinary_blinks(
    n_samples: int,
    sampling_rate_hz: float,
    events: tuple[StimulusEvent, ...],
    settings: SyntheticEyeSettings,
    rng: np.random.Generator,
) -> np.ndarray:
    """Blink after some of the pictures, whatever their type."""
    # Step 1: choose this person's blink rate. The average over many people is the setting.
    spread = settings.blink_rate_spread
    blinks_per_minute = settings.blinks_per_minute * rng.lognormal(-spread**2 / 2, spread)

    # Step 2: turn the rate into the chance of a blink after each picture.
    minutes = n_samples / sampling_rate_hz / 60
    blink_chance = blinks_per_minute * minutes / max(len(events), 1)

    # Step 3: add the blinks.
    signal = np.zeros(n_samples)
    for event in events:
        if rng.random() < blink_chance:
            delay_ms = max(0.0, rng.normal(settings.blink_delay_ms, settings.blink_delay_sd_ms))
            start = event.sample_index + round(delay_ms * sampling_rate_hz / 1000)
            _add_blink(signal, start, sampling_rate_hz, settings, rng)
    return signal


def _probe_blinks(
    n_samples: int,
    sampling_rate_hz: float,
    events: tuple[StimulusEvent, ...],
    blink_chance: float,
    settings: SyntheticEyeSettings,
    rng: np.random.Generator,
) -> np.ndarray:
    """Blink on purpose after some of the Probe pictures, while the P300 happens."""
    signal = np.zeros(n_samples)
    for event in events:
        if event.label is EventLabel.PROBE and rng.random() < blink_chance:
            delay_ms = rng.uniform(*settings.deliberate_blink_delay_range_ms)
            start = event.sample_index + round(delay_ms * sampling_rate_hz / 1000)
            _add_blink(signal, start, sampling_rate_hz, settings, rng)
    return signal


def _add_blink(
    signal: np.ndarray,
    start: int,
    sampling_rate_hz: float,
    settings: SyntheticEyeSettings,
    rng: np.random.Generator,
) -> None:
    """Add one smooth bump that starts at a sample; cut it off at the end of the recording."""
    size_uv = max(0.0, rng.normal(settings.blink_size_uv, settings.blink_size_sd_uv))
    duration_ms = rng.uniform(*settings.blink_duration_range_ms)
    blink = size_uv * UV_TO_V * np.hanning(max(1, round(duration_ms * sampling_rate_hz / 1000)))
    room = signal[start:start + blink.size]
    room += blink[:room.size]


def _eye_movements(
    n_samples: int,
    sampling_rate_hz: float,
    settings: SyntheticEyeSettings,
    rng: np.random.Generator,
) -> np.ndarray:
    """Look straight ahead, then jump to a new sideways position from time to time."""
    signal = np.zeros(n_samples)
    furthest_uv = settings.eye_movement_max_uv / 2  # From one side to the other is the full size.
    average_wait = settings.eye_movement_interval_s * sampling_rate_hz
    start = rng.exponential(average_wait)
    while start < n_samples:
        stop = start + rng.exponential(average_wait)
        signal[int(start):int(stop)] = rng.uniform(-furthest_uv, furthest_uv) * UV_TO_V
        start = stop
    return signal
