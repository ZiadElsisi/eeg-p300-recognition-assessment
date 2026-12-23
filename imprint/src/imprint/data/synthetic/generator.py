"""This file builds the synthetic signal.
 It takes the background parts from components.py and the brain's response from p300_generation.py,
  and adds them together into one NumPy array. This file returns only the signal. The participant's type is never included in it."""

from __future__ import annotations

import math
from numbers import Real

import numpy as np

from .components import (
    alpha_rhythm,
    brain_noise,
    component_rngs,
    line_noise,
    slow_drift,
)
from ...config.loader import load_config
from ...config.settings import ImprintConfig, SyntheticSettings
from ...core.events import StimulusEvent
from ...core.randomness import RNGPlan
from ...core.recording import ChannelInfo
from .eye_signals import generate_eye_signals
from .p300_generation import P300ResponseProfile, generate_p300_component
"""
This is a type alias.

It means that a function accepting ConfigInput can receive either:
1. A complete ImprintConfig object
2. A SyntheticSettings object by itself.

Because sometimes we want to generate only synthetic background signals, without needing the entire experiment configuration.
"""

ConfigInput = SyntheticSettings | ImprintConfig


def _synthetic_settings(cfg: ConfigInput | None) -> SyntheticSettings:
    if cfg is None:
        return load_config().synthetic
    if isinstance(cfg, ImprintConfig):
        return cfg.synthetic
    if isinstance(cfg, SyntheticSettings):
        return cfg
    raise TypeError("cfg must be an ImprintConfig or SyntheticSettings")


def generate_base_recording(cfg: ConfigInput, *, n_samples: int | None = None) -> np.ndarray:
    """Return zero-valued continuous data: (channels, samples), float64, volts."""
    cfg = _synthetic_settings(cfg)
    cfg.validate()
    sample_count = cfg.n_samples if n_samples is None else n_samples ## n_samples if we need fixed Number of samples
    if isinstance(sample_count, bool) or not isinstance(sample_count, int) or sample_count < 1:
        raise ValueError("n_samples must be a positive integer")
    return np.zeros((cfg.n_channels, sample_count), dtype=np.float64)


def generate_components(
    cfg: ConfigInput, *, seed: int | None = None, participant_id: str | None = None,
    n_samples: int | None = None,) -> dict[str, np.ndarray]:

    """Return each signal component separately, in volts."""
    cfg = _synthetic_settings(cfg)
    cfg.validate()
    rngs = component_rngs(cfg, seed=seed, participant_id=participant_id)
    return {
        "brain_noise": brain_noise(cfg, rngs["brain_noise"], n_samples),
        "alpha": alpha_rhythm(cfg, rngs["alpha"], n_samples),
        "line_noise": line_noise(cfg, rngs["line_noise"], n_samples),
        "drift": slow_drift(cfg, rngs["drift"], n_samples),
    }


def generate_recording_data(
    cfg: ConfigInput | None = None,
    *,
    seed: int | None = None,
    participant_id: str | None = None,
    events: tuple[StimulusEvent, ...] = (),
    channels: tuple[ChannelInfo, ...] | None = None,
    p300_profile: P300ResponseProfile | None = None,
    duration_s: float | None = None,
    extra_probe_blink_chance: float = 0.0,
) -> np.ndarray:
    """Return synthetic continuous EEG: (channels, samples), float64, volts.

    This function returns signal data only. Participant condition and other
    evaluation labels must be generated and returned separately by a source
    adapter; they are never embedded in this array.
    """
    config_input = cfg
    synthetic_cfg = _synthetic_settings(cfg)
    synthetic_cfg.validate()
    sampling_rate = (
        float(cfg.signal.sampling_rate)
        if isinstance(cfg, ImprintConfig)
        else float(synthetic_cfg.sampling_rate)
    )
    if duration_s is None: ## passed If we nees full session Duration ## Impppppp
        n_samples = synthetic_cfg.n_samples
    else:
        is_real_number = isinstance(duration_s, Real) and not isinstance(duration_s, bool)
        if not is_real_number or not math.isfinite(float(duration_s)) or duration_s <= 0:
            raise ValueError("duration_s must be a positive finite number")

        n_samples = math.ceil(float(duration_s) * sampling_rate)
    data = generate_base_recording(synthetic_cfg, n_samples=n_samples) ## Create The base Recording Data

    for comp in generate_components(synthetic_cfg, seed=seed, participant_id=participant_id, n_samples=n_samples).values(): # Loop on different Generated Components and add them
        if comp.shape != data.shape:
            raise ValueError(f"component shape {comp.shape} does not match recording shape {data.shape}")
        data += comp
    if p300_profile is not None: ## If we passed The Profile to creaate P300
        if not isinstance(config_input, ImprintConfig):
            raise ValueError("P300 generation requires an ImprintConfig with synthetic_p300 settings")
        if channels is None:
            raise ValueError("channel metadata is required when generating P300 responses")
        p300 = generate_p300_component(
            n_samples=n_samples,
            sampling_rate_hz=config_input.signal.sampling_rate,
            channels=channels,
            events=events,
            primary_channel=config_input.signal.primary_p300_channel,
            settings=config_input.synthetic_p300,
            profile=p300_profile,
            rng=RNGPlan(config_input.synthetic.seed if seed is None else seed, participant_id).generator("p300"),
        )
        if p300.shape != data.shape:
            raise ValueError(f"P300 component shape {p300.shape} does not match recording shape {data.shape}")
        data += p300
    if events and channels is not None and isinstance(config_input, ImprintConfig): ## Blinks come after pictures, so they need events
        data += generate_eye_signals(
            n_samples=n_samples,
            sampling_rate_hz=sampling_rate,
            channels=channels,
            events=events,
            settings=config_input.synthetic_eye,
            rng=RNGPlan(config_input.synthetic.seed if seed is None else seed, participant_id).generator("eye_signals"),
            extra_probe_blink_chance=extra_probe_blink_chance,
        )
    return data
