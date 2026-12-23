"""This file controls all the randomness in the project.
 It takes one seed and creates a separate source of random numbers, called a stream,
  for each part that needs one. The same seed and participant ID always give the same random numbers,
  so every result can be repeated."""

from __future__ import annotations

import hashlib
from numbers import Integral
from typing import Any

import numpy as np

RNG_STRATEGY = "sha256-participant-key/seedsequence-v1"
# Streams of RNGPlan, used by the simulator.
STREAM_IDS = {
    "brain_noise": 0,
    "alpha": 1,
    "line_noise": 2,
    "drift": 3,
    "events": 4,
    "p300": 5,
    "recognition": 6,
    "eye_signals": 7,
}


def validate_seed(seed) -> int:
    """Validate the seed and return an integer."""
    if isinstance(seed, bool) or not isinstance(seed, Integral):
        raise ValueError("seed must be an integer")
    if seed < 0:
        raise ValueError("seed must be >= 0")
    return int(seed)


def participant_key(participant_id: str | None) -> tuple[int, ...]:
    """Hash the participant identifier so streams are stable and order-independent."""
    if participant_id is None:
        return ()
    digest = hashlib.sha256(participant_id.encode("utf-8")).digest()
    return tuple(int.from_bytes(digest[i:i + 4], "little") for i in range(0, 16, 4))


class RNGPlan:
    """Create named generators without shared mutable state or order dependence."""

    def __init__(self, root_seed: int, participant_id: str | None = None) -> None:
        self.root_seed = validate_seed(root_seed)
        self.participant_id = participant_id
        self._participant_key = participant_key(participant_id)

    def generator(self, stream: str) -> np.random.Generator:
        # It uses the participant ID and the stream ID and the seed to create a sequence
        try:
            stream_id = STREAM_IDS[stream]
        except KeyError as exc:
            raise ValueError(f"unknown RNG stream: {stream}") from exc
        sequence = np.random.SeedSequence(
            self.root_seed, spawn_key=(*self._participant_key, stream_id)
        )
        return np.random.default_rng(sequence)

    def provenance(self) -> dict[str, Any]:
        streams = {}
        for name, stream_id in STREAM_IDS.items():
            sequence = np.random.SeedSequence(
                self.root_seed, spawn_key=(*self._participant_key, stream_id)
            )
            streams[name] = {
                "stream_id": stream_id,
                "spawn_key": list(sequence.spawn_key),
                "seed_state": sequence.generate_state(4).tolist(),
            }
        return {
            "root_seed": self.root_seed,
            "strategy": RNG_STRATEGY,
            "generator_version": "imprint.synthetic.background-p300.v3",
            "numpy_version": np.__version__,
            "participant_key": list(self._participant_key),
            "bit_generator": "PCG64",
            "streams": streams,
        }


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
