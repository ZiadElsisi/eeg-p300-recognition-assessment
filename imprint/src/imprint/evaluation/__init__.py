"""Evaluation-only utilities, including synthetic ground-truth access."""

from .ground_truth import (
    Participant,
    ParticipantCohort,
    ParticipantCondition,
    assign_participant_conditions,
    ground_truth_for_recording,
)

from .synthetic_generation import (
    generate_recordings_for_cohort,
    response_profile_for_condition,
)

from .study import evaluate_study


__all__ = [
    "Participant",
    "ParticipantCohort",
    "ParticipantCondition",
    "assign_participant_conditions",
    "ground_truth_for_recording",
    "generate_recordings_for_cohort",
    "response_profile_for_condition",
    "evaluate_study",
]
