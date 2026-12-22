"""Deterministic synthetic EEG signal generation."""

from ...config import GeneratorConfig
from .generator import generate_base_recording, generate_components, generate_recording_data
from .source import SyntheticDataSource
from .randomness import RNGPlan, RNG_STRATEGY, participant_rng
from .p300_generation import P300ResponseProfile, generate_p300_component

__all__ = [
    "GeneratorConfig",
    "generate_base_recording",
    "generate_components",
    "generate_recording_data",
    "SyntheticDataSource",
    "RNGPlan",
    "RNG_STRATEGY",
    "participant_rng",
    "P300ResponseProfile",
    "generate_p300_component",
]
