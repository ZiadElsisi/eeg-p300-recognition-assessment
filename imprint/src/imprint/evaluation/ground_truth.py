"""Evaluation-only synthetic participant conditions.

Nothing in the production recording/source or event contracts imports this
module. Evaluation code may use participant IDs to join outcomes to truth.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from numbers import Integral
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from ..core.recording import Recording
from ..core.value_validation import validate_observable_text

_COHORT_SCHEMA = "imprint.synthetic-participant-conditions.v1"


class ParticipantCondition(str, Enum):
    """One of the five simulated participant conditions (evaluation truth)."""

    KNOWING = "KNOWS"
    KNOWS = "KNOWS"  # Backward-compatible name.
    INNOCENT = "DOES_NOT_KNOW"
    DOES_NOT_KNOW = "DOES_NOT_KNOW"  # Backward-compatible name.
    COUNTERMEASURES = "COUNTERMEASURES"
    INATTENTIVE = "INATTENTIVE"
    DELIBERATE_PROBE_BLINKERS = "DELIBERATE_PROBE_BLINKERS"


@dataclass(frozen=True)
class Participant:
    """Evaluation-only participant identity and simulated condition."""

    participant_id: str
    condition: ParticipantCondition

    def __post_init__(self) -> None:
        if not isinstance(self.participant_id, str) or not self.participant_id.strip():
            raise ValueError("participant_id must be a non-empty string")
        validate_observable_text(self.participant_id, field="participant_id")
        if not isinstance(self.condition, ParticipantCondition):
            raise ValueError("condition must be a ParticipantCondition value")


@dataclass(frozen=True)
class ParticipantCohort:
    """Serializable evaluation truth, stored separately from recordings."""

    participants: tuple[Participant, ...]
    seed: int

    def __post_init__(self) -> None:
        if not isinstance(self.participants, tuple) or not self.participants:
            raise ValueError("participants must be a non-empty tuple")
        if any(not isinstance(person, Participant) for person in self.participants):
            raise ValueError("participants must contain Participant instances")
        ids = [person.participant_id for person in self.participants]
        if len(ids) != len(set(ids)):
            raise ValueError("participant IDs must be unique")
        if isinstance(self.seed, bool) or not isinstance(self.seed, Integral) or self.seed < 0:
            raise ValueError("seed must be a non-negative integer")

    def condition_for(self, participant_id: str) -> ParticipantCondition:
        """Retrieve truth for an opaque participant ID in evaluation code."""
        for participant in self.participants:
            if participant.participant_id == participant_id:
                return participant.condition
        raise KeyError(f"No ground truth for participant {participant_id!r}")

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": _COHORT_SCHEMA,
            "seed": int(self.seed),
            "participants": [
                {"participant_id": p.participant_id, "condition": p.condition.value}
                for p in self.participants
            ],
        }

    def save(self, path: str | Path) -> Path:
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return output_path

    @classmethod
    def from_dict(cls, data: object) -> "ParticipantCohort":
        if not isinstance(data, dict) or data.get("schema") != _COHORT_SCHEMA:
            raise ValueError(f"Expected cohort schema {_COHORT_SCHEMA!r}")
        records = data.get("participants")
        if not isinstance(records, list):
            raise ValueError("participants must be a list")
        participants = []
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("each participant record must be an object")
            try:
                condition = ParticipantCondition(record.get("condition"))
            except (TypeError, ValueError) as exc:
                raise ValueError("participant condition is unsupported") from exc
            participants.append(Participant(record.get("participant_id"), condition))
        return cls(tuple(participants), data.get("seed"))

    @classmethod
    def load(cls, path: str | Path) -> "ParticipantCohort":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def assign_participant_conditions(
    participant_ids: Sequence[str],
    condition_counts: Mapping[ParticipantCondition, int],
    *,
    seed: int,
) -> ParticipantCohort:
    def _check_Inputs() -> None:
        """Assign exact condition counts reproducibly, for evaluation only."""
        if isinstance(participant_ids, (str, bytes)):
            raise ValueError("participant_ids must be a sequence of unique IDs")
        try:
            ids = tuple(participant_ids)
        except TypeError as exc:
            raise ValueError("participant_ids must be a sequence of unique IDs") from exc
        if not ids or any(not isinstance(value, str) or not value.strip() for value in ids):
            raise ValueError("participant IDs must be non-empty strings")
        if len(ids) != len(set(ids)):
            raise ValueError("participant IDs must be unique")
        if not isinstance(condition_counts, Mapping) or any(
            not isinstance(condition, ParticipantCondition) for condition in condition_counts
        ):
            raise ValueError("condition_counts must map ParticipantCondition to counts")
        if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
            raise ValueError("seed must be a non-negative integer")


    _check_Inputs()
    ids = tuple(participant_ids)

    counts: dict[ParticipantCondition, int] = {}

    for condition in ParticipantCondition:
        count = condition_counts.get(condition, 0)
        if isinstance(count, bool) or not isinstance(count, Integral) or count < 0:
            raise ValueError("condition counts must be non-negative integers")
        counts[condition] = int(count)
    if sum(counts.values()) != len(ids):
        raise ValueError("condition counts must sum to the number of participant IDs")

    assignments = []

    for condition in ParticipantCondition:
        for _ in range(counts[condition]):
            assignments.append(condition)

    order = np.random.default_rng(int(seed)).permutation(len(ids))
    participants = tuple(
        Participant(participant_id, assignments[index])
        for participant_id, index in zip(ids, order)
    )
    return ParticipantCohort(participants, int(seed))


def ground_truth_for_recording(
    recording: Recording, cohort: ParticipantCohort
) -> ParticipantCondition:
    """Join an observable recording to its condition in the evaluation layer."""
    if not isinstance(recording, Recording):
        raise TypeError("recording must be a Recording")
    if not isinstance(cohort, ParticipantCohort):
        raise TypeError("cohort must be a ParticipantCohort")
    participant_id = recording.metadata.get("participant_id")
    if not isinstance(participant_id, str) or not participant_id:
        raise ValueError("recording metadata must contain an opaque participant_id")
    return cohort.condition_for(participant_id)


__all__ = [
    "Participant", "ParticipantCohort", "ParticipantCondition",
    "assign_participant_conditions", "ground_truth_for_recording",
]
