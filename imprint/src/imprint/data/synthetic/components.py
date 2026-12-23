"""Background EEG components (adapted from the supplied IMPRINT-07 code).

Amplitudes are configured in microvolts. Every component is returned in volts,
shaped ``(channels, samples)``.
"""

from __future__ import annotations

from numbers import Integral

import numpy as np
from numpy.typing import NDArray

from ...config.settings import SyntheticSettings
from ...core.randomness import RNGPlan

FloatArray = NDArray[np.float64]
_COMPONENTS = ("brain_noise", "alpha", "line_noise", "drift")
_UV_TO_V = 1e-6
_FULL_CIRCLE = (0, 2 * np.pi)


def _sample_count(cfg: SyntheticSettings, n_samples: int | None) -> int:
    """Return ``n_samples`` when given, otherwise the configured recording length."""
    if n_samples is None:
        return cfg.n_samples
    if isinstance(n_samples, bool) or not isinstance(n_samples, Integral) or n_samples < 1:
        raise ValueError("n_samples must be a positive integer")
    return int(n_samples)


def _per_channel(cfg: SyntheticSettings, rng: np.random.Generator, bounds: tuple[float, float]) -> FloatArray:
    """Draw one random value per channel, shaped to broadcast over samples."""
    return rng.uniform(*bounds, size=(cfg.n_channels, 1))


def time_axis(cfg: SyntheticSettings, n_samples: int | None = None) -> FloatArray:
    """Time of each sample in seconds, shape ``(n_samples,)``."""
    return np.arange(_sample_count(cfg, n_samples), dtype=np.float64) / cfg.sampling_rate


def component_rngs(
    cfg: SyntheticSettings, *, seed: int | None = None, participant_id: str | None = None
) -> dict[str, np.random.Generator]:
    """Create one reproducible stream per participant and component.

    Separate streams mean that toggling one component leaves the others unchanged.
    """
    plan = RNGPlan(cfg.seed if seed is None else seed, participant_id)
    return {name: plan.generator(name) for name in _COMPONENTS}


# The order of the random draws below is part of the output: reordering them
# changes every generated recording, even with the same seed.


def brain_noise(cfg: SyntheticSettings, rng: np.random.Generator, n_samples: int | None = None) -> FloatArray:
    """Approximate 1/f background with exact configured per-channel standard deviation."""
    n = _sample_count(cfg, n_samples)
    if cfg.brain_noise_uv == 0 or n < 2:
        return np.zeros((cfg.n_channels, n))

    spectrum = np.fft.rfft(rng.standard_normal((cfg.n_channels, n)), axis=1)
    frequencies = np.fft.rfftfreq(n, d=1.0 / cfg.sampling_rate)
    scale = np.zeros_like(frequencies)  # stays 0 at 0 Hz, which removes the mean
    scale[1:] = 1.0 / np.sqrt(frequencies[1:])
    pink = np.fft.irfft(spectrum * scale, n=n, axis=1)
    standard_deviation = pink.std(axis=1, keepdims=True)
    standard_deviation[standard_deviation == 0] = 1.0
    return pink / standard_deviation * (cfg.brain_noise_uv * _UV_TO_V)


def alpha_rhythm(cfg: SyntheticSettings, rng: np.random.Generator, n_samples: int | None = None) -> FloatArray:
    """Generate a shared alpha frequency with channel-specific phase, gain and envelope."""
    n = _sample_count(cfg, n_samples)
    if cfg.alpha_uv == 0:
        return np.zeros((cfg.n_channels, n))

    frequency = rng.uniform(*cfg.alpha_band_hz)
    phase = _per_channel(cfg, rng, _FULL_CIRCLE)
    gain = _per_channel(cfg, rng, cfg.alpha_channel_gain_range)
    envelope_frequency = rng.uniform(*cfg.alpha_envelope_frequency_range_hz)
    envelope_phase = _per_channel(cfg, rng, _FULL_CIRCLE)
    time = time_axis(cfg, n)
    envelope = 1.0 + cfg.alpha_envelope_modulation * np.sin(
        2 * np.pi * envelope_frequency * time + envelope_phase
    )
    return cfg.alpha_uv * _UV_TO_V * gain * envelope * np.sin(2 * np.pi * frequency * time + phase)


def line_noise(cfg: SyntheticSettings, rng: np.random.Generator, n_samples: int | None = None) -> FloatArray:
    """Generate configured mains interference with a per-channel phase and gain."""
    n = _sample_count(cfg, n_samples)
    if cfg.line_noise_uv == 0:
        return np.zeros((cfg.n_channels, n))

    phase = _per_channel(cfg, rng, _FULL_CIRCLE)
    gain = _per_channel(cfg, rng, cfg.line_channel_gain_range)
    time = time_axis(cfg, n)
    return cfg.line_noise_uv * _UV_TO_V * gain * np.sin(2 * np.pi * cfg.line_freq_hz * time + phase)


def slow_drift(cfg: SyntheticSettings, rng: np.random.Generator, n_samples: int | None = None) -> FloatArray:
    """Sum the configured number of slow sinusoids, normalized to the configured peak."""
    n = _sample_count(cfg, n_samples)
    if cfg.drift_uv == 0:
        return np.zeros((cfg.n_channels, n))

    size = (cfg.n_channels, cfg.drift_component_count, 1)
    frequencies = rng.uniform(*cfg.drift_band_hz, size=size)
    phases = rng.uniform(*_FULL_CIRCLE, size=size)
    weights = rng.uniform(*cfg.drift_component_weight_range, size=size)
    time = time_axis(cfg, n)
    drift = (weights * np.sin(2 * np.pi * frequencies * time + phases)).sum(axis=1)
    peak = np.abs(drift).max(axis=1, keepdims=True)
    peak[peak == 0] = 1.0
    return drift / peak * (cfg.drift_uv * _UV_TO_V)
