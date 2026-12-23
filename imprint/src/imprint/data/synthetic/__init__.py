"""Deterministic synthetic EEG signal generation."""

import sys

from ...config import GeneratorConfig
from ...core import randomness
from ...core.randomness import RNGPlan, RNG_STRATEGY, participant_rng
from .eye_signals import make_calibration
from .generator import generate_base_recording, generate_components, generate_recording_data
from .source import SyntheticDataSource
from .p300_generation import P300ResponseProfile, generate_p300_component

# Older code imports from imprint.data.synthetic.randomness. That file is now
# core/randomness.py, so the old name points to it.
sys.modules[f"{__name__}.randomness"] = randomness

__all__ = [
    "GeneratorConfig",
    "generate_base_recording",
    "generate_components",
    "generate_recording_data",
    "make_calibration",
    "SyntheticDataSource",
    "RNGPlan",
    "RNG_STRATEGY",
    "participant_rng",
    "P300ResponseProfile",
    "generate_p300_component",
]
