"""Seed check and participant-specific random numbers shared across Imprint."""

from __future__ import annotations

import hashlib
from numbers import Integral

import numpy as np


def validate_seed(seed) -> int:
    """Validate the seed and return an integer."""
    if isinstance(seed, bool) or not isinstance(seed, Integral):
        raise ValueError("seed must be an integer")
    if seed < 0:
        raise ValueError("seed must be >= 0")
    return int(seed)


def participant_rng(
    root_seed: int,
    participant_id: str,
    stream: str,
) -> np.random.Generator:
    """Create a stable, participant-specific generator for a named analysis stream.

    The namespace and stream name are included in the digest so analysis
    streams remain independent of synthetic-generation streams and one another.
    Recreating the same inputs intentionally recreates the stream from its start.
    """
    seed = validate_seed(root_seed)
    if not isinstance(participant_id, str) or not participant_id.strip():
        raise ValueError("participant_id must be a non-empty string")
    if not isinstance(stream, str) or not stream.strip():
        raise ValueError("stream must be a non-empty string")

    digest = hashlib.sha256(
        f"imprint.analysis.{stream}:{participant_id}".encode("utf-8")
    ).digest()
    spawn_key = tuple(
        int.from_bytes(digest[index:index + 4], "little")
        for index in range(0, 16, 4)
    )
    sequence = np.random.SeedSequence(seed, spawn_key=spawn_key)
    return np.random.default_rng(sequence)
