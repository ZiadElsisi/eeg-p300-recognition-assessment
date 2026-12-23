""" orchestration for condition-conditioned synthetic studies.

Ground truth is consulted here to select a numeric response profile. Neither
the profile nor the condition is stored as a label on the returned Recording.
"""

from __future__ import annotations

from collections.abc import Mapping

from ..config.settings import ImprintConfig, SyntheticEyeSettings, SyntheticP300Settings
from ..core.events import StimulusEvent
from ..core.randomness import validate_seed
from ..core.recording import Recording
from ..data.synthetic.p300_generation import P300ResponseProfile
from ..data.synthetic.schedule import generate_event_schedule
from ..data.synthetic.source import SyntheticDataSource
from .ground_truth import ParticipantCohort, ParticipantCondition


def response_profile_for_condition(
    condition: ParticipantCondition, settings: SyntheticP300Settings
) -> P300ResponseProfile:
    """Map evaluation truth to a numeric, label-free P300 response profile.

    The amplitudes are provisional model controls, not established participant
    physiology. Countermeasures are represented by elevating every trial of a
    configured number of Irrelevance pictures to the Probe-like level; this is an explicit
    simplified scenario, not a detailed behavioral countermeasure model.
    """
    if not isinstance(condition, ParticipantCondition):
        raise TypeError("condition must be a ParticipantCondition")
    if not isinstance(settings, SyntheticP300Settings):
        raise TypeError("settings must be SyntheticP300Settings")
    recognized = settings.recognized_amplitude_uv
    baseline = settings.baseline_amplitude_uv
    target = settings.target_amplitude_uv
    selected_count = 0
    selected_amplitude = None

    if condition is ParticipantCondition.INNOCENT:
        probe = baseline
        irrelevance = baseline
    elif condition is ParticipantCondition.COUNTERMEASURES:
        probe = recognized
        irrelevance = baseline
        selected_count = settings.selected_irrelevance_count
        selected_amplitude = settings.selected_irrelevance_amplitude_uv
    elif condition is ParticipantCondition.INATTENTIVE:
        scale = settings.reduced_attention_amplitude_scale
        probe = recognized * scale
        irrelevance = baseline * scale
        target *= scale
    else:  # KNOWING and DELIBERATE_PROBE_BLINKERS share neural responses.
        probe = recognized
        irrelevance = baseline

    return P300ResponseProfile(
        probe_amplitude_uv=probe,
        irrelevance_amplitude_uv=irrelevance,
        target_amplitude_uv=target,
        selected_irrelevance_count=selected_count,
        selected_irrelevance_amplitude_uv=selected_amplitude,
    )


def extra_probe_blink_chance(condition: ParticipantCondition, settings: SyntheticEyeSettings) -> float:
    """Return the chance of an extra blink after each Probe picture; 0 unless they blink on purpose."""
    if condition is ParticipantCondition.DELIBERATE_PROBE_BLINKERS:
        return settings.deliberate_blink_chance
    return 0.0


def generate_recordings_for_cohort(
    config: ImprintConfig,
    cohort: ParticipantCohort,
    events_by_participant: Mapping[str, tuple[StimulusEvent, ...]] | None = None,
    *,
    seed: int | None = None,
) -> dict[str, Recording]:
    """Generate event-related recordings from a separate evaluation cohort.

    This simulation orchestration is deliberately located under evaluation.
    Only each numeric response profile crosses into ``SyntheticDataSource``.
    The returned mapping contains ordinary Recordings and carries no truth.
    """
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be an ImprintConfig")
    if not isinstance(cohort, ParticipantCohort):
        raise TypeError("cohort must be a ParticipantCohort")
    participant_ids = {person.participant_id for person in cohort.participants}
    actual_seed = validate_seed(config.synthetic.seed if seed is None else seed)

    if events_by_participant is None:
        event_map = {
            participant.participant_id: tuple(
                generate_event_schedule(config, participant.participant_id, seed=actual_seed)
            )
            for participant in cohort.participants
        }
    else:
        if not isinstance(events_by_participant, Mapping):
            raise TypeError("events_by_participant must map participant IDs to event tuples")
        event_map = events_by_participant
    if set(event_map) != participant_ids:
        raise ValueError("events_by_participant must contain exactly the cohort participant IDs")

    recordings = {}
    for participant in cohort.participants:
        events = event_map[participant.participant_id]
        if not isinstance(events, tuple) or any(not isinstance(event, StimulusEvent) for event in events):
            raise TypeError("each participant event schedule must be a tuple of StimulusEvent values")
        if any(event.participant_id != participant.participant_id for event in events):
            raise ValueError("each event schedule must match its participant ID")
        profile = response_profile_for_condition(participant.condition, config.synthetic_p300)
        recording = SyntheticDataSource(
            config,
            participant_id=participant.participant_id,
            events=events,
            seed=actual_seed,
            p300_profile=profile,
            extra_probe_blink_chance=extra_probe_blink_chance(participant.condition, config.synthetic_eye),
        ).load()
        if recording.events != events:
            raise RuntimeError("generated Recording did not preserve its complete stimulus schedule")
        recordings[participant.participant_id] = recording
    return recordings


__all__ = ["extra_probe_blink_chance", "generate_recordings_for_cohort", "response_profile_for_condition"]
