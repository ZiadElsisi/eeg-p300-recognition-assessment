"""Event-linked reaction times and an independent experimental anomaly screen."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from numbers import Integral, Real

import numpy as np

from imprint.analysis.results import CheckResult, CheckStatus
from imprint.config.settings import ImprintConfig
from imprint.core.events import EventLabel


class ReactionTimeEventKind(str, Enum):
    STIMULUS = "stimulus"
    RESPONSE = "response"
    OTHER = "other"


class ReactionTimeLinkStatus(str, Enum):
    MATCHED = "matched"
    MISSING_RESPONSE = "missing_response"
    MULTIPLE_RESPONSES = "multiple_responses"
    AMBIGUOUS = "ambiguous"
    INVALID_TIMESTAMP = "invalid_timestamp"
    INVALID_METADATA = "invalid_metadata"


class ReactionTimeTimingBasis(str, Enum):
    TIMESTAMPS = "timestamps"
    SAMPLE_INDICES = "sample_indices"


class ReactionTimeIssueKind(str, Enum):
    UNMATCHED_RESPONSE = "unmatched_response"
    UNMATCHED_EVENT = "unmatched_event"
    TIMESTAMP_UNAVAILABLE = "timestamp_unavailable"
    INVALID_TIMESTAMP = "invalid_timestamp"
    INVALID_METADATA = "invalid_metadata"
    UNKNOWN_RESPONSE_CODE = "unknown_response_code"
    AMBIGUOUS_PAIRING = "ambiguous_pairing"
    NON_CHRONOLOGICAL_EVENT = "non_chronological_event"


@dataclass(frozen=True)
class ReactionTimeEvent:
    """One source event, retaining identity and original timing metadata.

    ``stimulus_identity`` and ``response_identity`` preserve the source event
    code (for ERP Core P3, the TSV ``value`` column). Invalid optional fields
    are represented as ``None`` and described in ``issues`` by adapters.
    """

    participant_id: str
    event_id: str
    event_kind: ReactionTimeEventKind
    onset_s: float | None
    duration_s: float | None
    sample_index: int | None
    trial_type: str
    stimulus_identity: str | None = None
    stim_file: str | None = None
    response_identity: str | None = None
    response_correct: bool | None = None
    raw_value: str = ""
    issues: tuple[str, ...] = ()
    category: EventLabel | None = None

    def __post_init__(self) -> None:
        for name in ("participant_id", "event_id", "trial_type"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if not isinstance(self.event_kind, ReactionTimeEventKind):
            raise TypeError("event_kind must be a ReactionTimeEventKind")
        if self.category is not None and not isinstance(self.category, EventLabel):
            raise TypeError("category must be an EventLabel or None")
        for name in ("stimulus_identity", "stim_file", "response_identity", "raw_value"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{name} must be a string or None")
        for name in ("onset_s", "duration_s"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(float(value))
                or value < 0
            ):
                raise ValueError(f"{name} must be a finite non-negative value or None")
        if self.sample_index is not None and (
            isinstance(self.sample_index, bool)
            or not isinstance(self.sample_index, Integral)
            or self.sample_index < 0
        ):
            raise ValueError("sample_index must be a non-negative integer or None")
        if self.response_correct is not None and not isinstance(self.response_correct, bool):
            raise TypeError("response_correct must be bool or None")
        if not isinstance(self.issues, tuple) or any(not isinstance(issue, str) for issue in self.issues):
            raise TypeError("issues must be a tuple of strings")


@dataclass(frozen=True)
class EventLinkedReactionTime:
    """A stimulus and its unique response, or an explicit non-match state."""

    participant_id: str
    stimulus_event: ReactionTimeEvent | None
    response_events: tuple[ReactionTimeEvent, ...]
    status: ReactionTimeLinkStatus
    candidate_reaction_time_ms: float | None
    reason: str
    timing_basis: ReactionTimeTimingBasis | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.participant_id, str) or not self.participant_id.strip():
            raise ValueError("participant_id must be a non-empty string")
        if not isinstance(self.status, ReactionTimeLinkStatus):
            raise TypeError("status must be a ReactionTimeLinkStatus")
        if self.timing_basis is not None and not isinstance(self.timing_basis, ReactionTimeTimingBasis):
            raise TypeError("timing_basis must be a ReactionTimeTimingBasis or None")
        if not isinstance(self.response_events, tuple) or any(
            not isinstance(event, ReactionTimeEvent) for event in self.response_events
        ):
            raise TypeError("response_events must be a tuple of ReactionTimeEvent values")
        if self.stimulus_event is not None and (
            not isinstance(self.stimulus_event, ReactionTimeEvent)
            or self.stimulus_event.event_kind is not ReactionTimeEventKind.STIMULUS
        ):
            raise ValueError("stimulus_event must be a stimulus ReactionTimeEvent or None")
        if self.stimulus_event is not None and self.stimulus_event.participant_id != self.participant_id:
            raise ValueError("linked events must share participant_id")
        if any(
            event.event_kind is not ReactionTimeEventKind.RESPONSE
            or event.participant_id != self.participant_id
            for event in self.response_events
        ):
            raise ValueError("response_events must be response events for the same participant")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        if self.status is ReactionTimeLinkStatus.MATCHED:
            if self.stimulus_event is None or len(self.response_events) != 1:
                raise ValueError("a matched RT requires one stimulus and one response")
            if (
                self.candidate_reaction_time_ms is None
                or not math.isfinite(self.candidate_reaction_time_ms)
                or isinstance(self.candidate_reaction_time_ms, bool)
                or self.candidate_reaction_time_ms <= 0
            ):
                raise ValueError("a matched RT requires a finite positive duration")
            if self.timing_basis is None:
                stimulus = self.stimulus_event
                response = self.response_events[0]
                if stimulus.onset_s is not None and response.onset_s is not None:
                    object.__setattr__(self, "timing_basis", ReactionTimeTimingBasis.TIMESTAMPS)
                else:
                    raise ValueError("a sample-based matched RT must declare its timing_basis")
        elif self.candidate_reaction_time_ms is not None:
            raise ValueError("unmatched RT records cannot contain a candidate duration")


@dataclass(frozen=True)
class ReactionTimeIssue:
    kind: ReactionTimeIssueKind
    event_ids: tuple[str, ...]
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ReactionTimeIssueKind):
            raise TypeError("kind must be a ReactionTimeIssueKind")
        if not isinstance(self.event_ids, tuple) or any(
            not isinstance(event_id, str) or not event_id.strip()
            for event_id in self.event_ids
        ):
            raise TypeError("event_ids must be a tuple of non-empty strings")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")


@dataclass(frozen=True)
class ReactionTimeExtraction:
    """All candidate links and issues; source events remain available verbatim."""

    events: tuple[ReactionTimeEvent, ...]
    links: tuple[EventLinkedReactionTime, ...]
    issues: tuple[ReactionTimeIssue, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.events, tuple) or any(
            not isinstance(event, ReactionTimeEvent) for event in self.events
        ):
            raise TypeError("events must be a tuple of ReactionTimeEvent values")
        if not isinstance(self.links, tuple) or any(
            not isinstance(link, EventLinkedReactionTime) for link in self.links
        ):
            raise TypeError("links must be a tuple of EventLinkedReactionTime values")
        if not isinstance(self.issues, tuple) or any(
            not isinstance(issue, ReactionTimeIssue) for issue in self.issues
        ):
            raise TypeError("issues must be a tuple of ReactionTimeIssue values")


@dataclass(frozen=True)
class ScoredReactionTimeCandidate:
    """One valid candidate and its within-participant log-RT modified z-score."""

    stimulus_event_id: str
    response_event_id: str
    stimulus_onset_s: float | None
    response_onset_s: float | None
    reaction_time_ms: float
    response_correct: bool | None
    modified_z_score: float
    timing_basis: ReactionTimeTimingBasis
    stimulus_sample_index: int | None
    response_sample_index: int | None

    def __post_init__(self) -> None:
        for name in ("stimulus_event_id", "response_event_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        for name in ("reaction_time_ms", "modified_z_score"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(float(value)):
                raise ValueError(f"{name} must be finite")
        for name in ("stimulus_onset_s", "response_onset_s"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(float(value))
                or value < 0
            ):
                raise ValueError(f"{name} must be finite and non-negative or None")
        if not isinstance(self.timing_basis, ReactionTimeTimingBasis):
            raise TypeError("timing_basis must be a ReactionTimeTimingBasis")
        if self.timing_basis is ReactionTimeTimingBasis.TIMESTAMPS and (
            self.stimulus_onset_s is None or self.response_onset_s is None
        ):
            raise ValueError("timestamp-based candidates must retain both event timestamps")
        if self.timing_basis is ReactionTimeTimingBasis.SAMPLE_INDICES and (
            self.stimulus_sample_index is None or self.response_sample_index is None
        ):
            raise ValueError("sample-based candidates must retain both sample indices")
        for name in ("stimulus_sample_index", "response_sample_index"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, Integral) or value < 0
            ):
                raise ValueError(f"{name} must be a non-negative integer or None")
        if self.reaction_time_ms <= 0:
            raise ValueError("reaction_time_ms must be positive")
        if self.response_correct is not None and not isinstance(self.response_correct, bool):
            raise TypeError("response_correct must be bool or None")


@dataclass(frozen=True)
class ReactionTimeAnomalyResult:
    """Independent participant-level anomaly result plus auditable candidates."""

    participant_id: str | None
    check: CheckResult
    valid_candidate_count: int
    valid_candidate_links: tuple[EventLinkedReactionTime, ...]
    scored_candidates: tuple[ScoredReactionTimeCandidate, ...]
    anomalies: tuple[ScoredReactionTimeCandidate, ...]
    excluded_links: tuple[EventLinkedReactionTime, ...]
    response_policy_excluded_links: tuple[EventLinkedReactionTime, ...]
    response_policy: str
    issues: tuple[ReactionTimeIssue, ...]

    def __post_init__(self) -> None:
        if self.participant_id is not None and (
            not isinstance(self.participant_id, str) or not self.participant_id.strip()
        ):
            raise ValueError("participant_id must be a non-empty string or None")
        if not isinstance(self.check, CheckResult):
            raise TypeError("check must be a CheckResult")
        if (
            isinstance(self.valid_candidate_count, bool)
            or not isinstance(self.valid_candidate_count, Integral)
            or self.valid_candidate_count < 0
        ):
            raise ValueError("valid_candidate_count must be a non-negative integer")
        if not isinstance(self.valid_candidate_links, tuple) or any(
            not isinstance(link, EventLinkedReactionTime)
            or link.status is not ReactionTimeLinkStatus.MATCHED
            for link in self.valid_candidate_links
        ):
            raise TypeError("valid_candidate_links must contain only matched RT links")
        if len(self.valid_candidate_links) != self.valid_candidate_count:
            raise ValueError("valid_candidate_count must match valid_candidate_links")
        for name in ("scored_candidates", "anomalies"):
            values = getattr(self, name)
            if not isinstance(values, tuple) or any(
                not isinstance(value, ScoredReactionTimeCandidate) for value in values
            ):
                raise TypeError(f"{name} must be a tuple of ScoredReactionTimeCandidate values")
        if not isinstance(self.excluded_links, tuple) or any(
            not isinstance(link, EventLinkedReactionTime)
            or link.status is ReactionTimeLinkStatus.MATCHED
            for link in self.excluded_links
        ):
            raise TypeError("excluded_links must contain only non-matched RT links")
        if not isinstance(self.response_policy_excluded_links, tuple) or any(
            not isinstance(link, EventLinkedReactionTime)
            or link.status is not ReactionTimeLinkStatus.MATCHED
            for link in self.response_policy_excluded_links
        ):
            raise TypeError("response_policy_excluded_links must contain matched RT links")
        if self.response_policy not in {"include_all", "correct_only"}:
            raise ValueError("response_policy must be 'include_all' or 'correct_only'")
        if not isinstance(self.issues, tuple) or any(
            not isinstance(issue, ReactionTimeIssue) for issue in self.issues
        ):
            raise TypeError("issues must be a tuple of ReactionTimeIssue values")

    @property
    def anomaly_proportion(self) -> float | None:
        if not self.scored_candidates:
            return None
        return len(self.anomalies) / len(self.scored_candidates)


@dataclass(frozen=True)
class ReactionTimeDifferenceExclusion:
    """A linked trial excluded from the primary Probe/Irrelevance RT check."""

    link: EventLinkedReactionTime
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.link, EventLinkedReactionTime):
            raise TypeError("link must be an EventLinkedReactionTime")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")


@dataclass(frozen=True)
class InitialReactionTimeDifferenceResult:
    """Participant-level median RT comparison with auditable trial selection."""

    participant_id: str | None
    check: CheckResult
    probe_median_rt_ms: float | None
    irrelevance_median_rt_ms: float | None
    signed_difference_ms: float | None
    absolute_difference_ms: float | None
    threshold_ms: float
    minimum_valid_trials: int
    probe_links: tuple[EventLinkedReactionTime, ...]
    irrelevance_links: tuple[EventLinkedReactionTime, ...]
    excluded_links: tuple[ReactionTimeDifferenceExclusion, ...]
    issues: tuple[ReactionTimeIssue, ...]

    def __post_init__(self) -> None:
        if self.participant_id is not None and (
            not isinstance(self.participant_id, str) or not self.participant_id.strip()
        ):
            raise ValueError("participant_id must be a non-empty string or None")
        if not isinstance(self.check, CheckResult):
            raise TypeError("check must be a CheckResult")
        if not math.isfinite(self.threshold_ms) or self.threshold_ms <= 0:
            raise ValueError("threshold_ms must be finite and positive")
        if isinstance(self.minimum_valid_trials, bool) or not isinstance(self.minimum_valid_trials, Integral) or self.minimum_valid_trials < 1:
            raise ValueError("minimum_valid_trials must be a positive integer")
        for name in ("probe_median_rt_ms", "irrelevance_median_rt_ms", "signed_difference_ms", "absolute_difference_ms"):
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or (name.endswith("median_rt_ms") and value <= 0)):
                raise ValueError(f"{name} must be finite and positive when present")
        for name in ("probe_links", "irrelevance_links"):
            links = getattr(self, name)
            if not isinstance(links, tuple) or any(
                not isinstance(link, EventLinkedReactionTime)
                or link.status is not ReactionTimeLinkStatus.MATCHED
                or link.candidate_reaction_time_ms is None
                for link in links
            ):
                raise TypeError(f"{name} must contain matched RT links")
        medians_present = self.probe_median_rt_ms is not None and self.irrelevance_median_rt_ms is not None
        differences_present = self.signed_difference_ms is not None and self.absolute_difference_ms is not None
        if medians_present != differences_present:
            raise ValueError("medians and both difference values must be present or absent together")
        if medians_present:
            expected_signed = self.probe_median_rt_ms - self.irrelevance_median_rt_ms
            if not math.isclose(self.signed_difference_ms, expected_signed, rel_tol=1e-12, abs_tol=1e-9):
                raise ValueError("signed_difference_ms must equal Probe median minus Irrelevance median")
            if not math.isclose(self.absolute_difference_ms, abs(expected_signed), rel_tol=1e-12, abs_tol=1e-9):
                raise ValueError("absolute_difference_ms must equal the absolute signed difference")
            if len(self.probe_links) < self.minimum_valid_trials or len(self.irrelevance_links) < self.minimum_valid_trials:
                raise ValueError("medians require the configured minimum valid trials in both categories")
            if self.check.status not in (CheckStatus.PASSED, CheckStatus.DETECTED):
                raise ValueError("computed median differences require PASSED or DETECTED status")
        elif self.check.status in (CheckStatus.PASSED, CheckStatus.DETECTED):
            raise ValueError("PASSED/DETECTED status requires computed median differences")
        if not isinstance(self.excluded_links, tuple) or any(
            not isinstance(item, ReactionTimeDifferenceExclusion) for item in self.excluded_links
        ):
            raise TypeError("excluded_links must contain ReactionTimeDifferenceExclusion values")
        if not isinstance(self.issues, tuple) or any(
            not isinstance(issue, ReactionTimeIssue) for issue in self.issues
        ):
            raise TypeError("issues must contain ReactionTimeIssue values")


_MODIFIED_Z_SCALE = 0.6744897501960817
def extract_event_linked_reaction_times(
    events: tuple[ReactionTimeEvent, ...],
    *,
    sampling_frequency_hz: float | None = None,
) -> ReactionTimeExtraction:
    """Return RT candidates only for a unique event-sequence pairing.

    A response is associated only when there is exactly one pending stimulus,
    exactly one response before another stimulus, and no unrecognized event in
    that interval. Multiple pending stimuli, multiple responses, or intervening
    unsupported events are reported as ambiguous. No response is paired across
    a later stimulus. This is an extraction policy, not an anomaly or deception
    decision rule.
    """
    if not isinstance(events, tuple) or any(
        not isinstance(event, ReactionTimeEvent) for event in events
    ):
        raise TypeError("events must be a tuple of ReactionTimeEvent values")
    if sampling_frequency_hz is not None and (
        isinstance(sampling_frequency_hz, bool)
        or not isinstance(sampling_frequency_hz, Real)
        or not math.isfinite(float(sampling_frequency_hz))
        or sampling_frequency_hz <= 0
    ):
        raise ValueError("sampling_frequency_hz must be finite and positive when provided")
    participant_ids = {event.participant_id for event in events}
    if len(participant_ids) > 1:
        raise ValueError("reaction-time extraction accepts one participant at a time")
    event_ids = [event.event_id for event in events]
    if len(event_ids) != len(set(event_ids)):
        raise ValueError("reaction-time event IDs must be unique")

    links: list[EventLinkedReactionTime] = []
    issues: list[ReactionTimeIssue] = []
    for event in events:
        if event.onset_s is None and not any(
            "timestamp" in detail.casefold() for detail in event.issues
        ):
            issues.append(ReactionTimeIssue(
                ReactionTimeIssueKind.TIMESTAMP_UNAVAILABLE,
                (event.event_id,),
                "Event onset timestamp is unavailable; sample-based timing requires an explicit rate.",
            ))
        if event.event_kind is ReactionTimeEventKind.STIMULUS and event.stimulus_identity is None:
            issues.append(ReactionTimeIssue(
                ReactionTimeIssueKind.INVALID_METADATA,
                (event.event_id,),
                "Stimulus identity is missing.",
            ))
        if event.event_kind is ReactionTimeEventKind.RESPONSE and event.response_identity is None:
            issues.append(ReactionTimeIssue(
                ReactionTimeIssueKind.INVALID_METADATA,
                (event.event_id,),
                "Response identity is missing.",
            ))
        for detail in event.issues:
            lowered_detail = detail.casefold()
            if "timestamp" in lowered_detail:
                kind = ReactionTimeIssueKind.INVALID_TIMESTAMP
            elif "response code" in lowered_detail:
                kind = ReactionTimeIssueKind.UNKNOWN_RESPONSE_CODE
            else:
                kind = ReactionTimeIssueKind.INVALID_METADATA
            issues.append(ReactionTimeIssue(kind, (event.event_id,), detail))

    non_chronological_event_ids: set[str] = set()
    for attribute, description in (
        ("onset_s", "timestamps"),
        ("sample_index", "sample indices"),
    ):
        previous_event: ReactionTimeEvent | None = None
        previous_value: float | int | None = None
        for event in events:
            value = getattr(event, attribute)
            if value is None:
                continue
            if previous_value is not None and value < previous_value:
                assert previous_event is not None
                pair_ids = (previous_event.event_id, event.event_id)
                non_chronological_event_ids.update(pair_ids)
                issues.append(ReactionTimeIssue(
                    ReactionTimeIssueKind.NON_CHRONOLOGICAL_EVENT,
                    pair_ids,
                    f"Source row order disagrees with event {description}.",
                ))
            previous_event = event
            previous_value = value

    stimulus_indices = [
        index for index, event in enumerate(events)
        if event.event_kind is ReactionTimeEventKind.STIMULUS
    ]
    if not stimulus_indices:
        for event in events:
            kind = (
                ReactionTimeIssueKind.UNMATCHED_RESPONSE
                if event.event_kind is ReactionTimeEventKind.RESPONSE
                else ReactionTimeIssueKind.UNMATCHED_EVENT
            )
            issues.append(ReactionTimeIssue(kind, (event.event_id,), "No stimulus event is available to link."))
        return ReactionTimeExtraction(events, (), tuple(issues))

    first_stimulus_index = stimulus_indices[0]
    unmatched_response_ids: set[str] = set()
    for event in events[:first_stimulus_index]:
        kind = (
            ReactionTimeIssueKind.UNMATCHED_RESPONSE
            if event.event_kind is ReactionTimeEventKind.RESPONSE
            else ReactionTimeIssueKind.UNMATCHED_EVENT
        )
        issues.append(ReactionTimeIssue(kind, (event.event_id,), "Event precedes the first stimulus."))
        if event.event_kind is ReactionTimeEventKind.RESPONSE:
            unmatched_response_ids.add(event.event_id)

    pending_stimuli: list[ReactionTimeEvent] = []
    for position, stimulus_index in enumerate(stimulus_indices):
        stimulus = events[stimulus_index]
        next_index = (
            stimulus_indices[position + 1]
            if position + 1 < len(stimulus_indices)
            else len(events)
        )
        interval = events[stimulus_index + 1:next_index]
        responses = tuple(
            event for event in interval
            if event.event_kind is ReactionTimeEventKind.RESPONSE
        )
        unsupported = tuple(
            event for event in interval
            if event.event_kind is ReactionTimeEventKind.OTHER
        )
        pending_stimuli.append(stimulus)

        for event in unsupported:
            issues.append(ReactionTimeIssue(
                ReactionTimeIssueKind.UNMATCHED_EVENT,
                (event.event_id,),
                f"Unsupported event type {event.trial_type!r} cannot be used for RT pairing.",
            ))

        if not responses:
            continue

        if len(pending_stimuli) > 1 or len(responses) > 1 or unsupported:
            status = (
                ReactionTimeLinkStatus.MULTIPLE_RESPONSES
                if len(pending_stimuli) == 1 and len(responses) > 1 and not unsupported
                else ReactionTimeLinkStatus.AMBIGUOUS
            )
            for candidate_stimulus in pending_stimuli:
                links.append(EventLinkedReactionTime(
                    participant_id=candidate_stimulus.participant_id,
                    stimulus_event=candidate_stimulus,
                    response_events=responses,
                    status=status,
                    candidate_reaction_time_ms=None,
                    reason="Event order does not identify one unique stimulus-response pair.",
                ))
            issues.append(ReactionTimeIssue(
                ReactionTimeIssueKind.AMBIGUOUS_PAIRING,
                tuple(event.event_id for event in (*pending_stimuli, *responses, *unsupported)),
                "Multiple or unsupported events prevent a unique response pairing.",
            ))
            pending_stimuli.clear()
            continue

        response = responses[0]
        candidate_stimulus = pending_stimuli[0]
        pending_stimuli.clear()
        metadata_conflict = any(
            "conflicts with task events metadata" in detail.casefold()
            for event in (candidate_stimulus, response)
            for detail in event.issues
        )
        if metadata_conflict:
            link_status = ReactionTimeLinkStatus.INVALID_METADATA
            candidate_rt = None
            timing_basis = None
            reason = "Stimulus/response row type conflicts with the event code metadata."
        elif (
            candidate_stimulus.event_id in non_chronological_event_ids
            or response.event_id in non_chronological_event_ids
        ):
            link_status = ReactionTimeLinkStatus.INVALID_TIMESTAMP
            candidate_rt = None
            timing_basis = None
            reason = "Stimulus-response timing is inconsistent with source event order."
        elif candidate_stimulus.onset_s is not None and response.onset_s is not None:
            candidate_rt = (response.onset_s - candidate_stimulus.onset_s) * 1000.0
            timing_basis = ReactionTimeTimingBasis.TIMESTAMPS
            if not math.isfinite(candidate_rt) or candidate_rt <= 0:
                link_status = ReactionTimeLinkStatus.INVALID_TIMESTAMP
                candidate_rt = None
                timing_basis = None
                reason = "Response onset does not occur strictly after stimulus onset or yields an invalid duration."
            else:
                link_status = ReactionTimeLinkStatus.MATCHED
                reason = "One response followed one stimulus before the next stimulus event."
        elif (
            sampling_frequency_hz is not None
            and candidate_stimulus.sample_index is not None
            and response.sample_index is not None
        ):
            candidate_rt = (
                (response.sample_index - candidate_stimulus.sample_index)
                / float(sampling_frequency_hz)
                * 1000.0
            )
            timing_basis = ReactionTimeTimingBasis.SAMPLE_INDICES
            if not math.isfinite(candidate_rt) or candidate_rt <= 0:
                link_status = ReactionTimeLinkStatus.INVALID_TIMESTAMP
                candidate_rt = None
                timing_basis = None
                reason = "Response sample does not follow the stimulus sample or yields an invalid duration."
            else:
                link_status = ReactionTimeLinkStatus.MATCHED
                reason = (
                    "One response followed one stimulus; RT was calculated from sample indices "
                    f"at {float(sampling_frequency_hz):g} Hz."
                )
        else:
            link_status = ReactionTimeLinkStatus.INVALID_TIMESTAMP
            candidate_rt = None
            timing_basis = None
            reason = (
                "Valid timestamps are unavailable, and a sample-based RT requires both sample indices "
                "and an explicit sampling frequency."
            )
        links.append(EventLinkedReactionTime(
            participant_id=candidate_stimulus.participant_id,
            stimulus_event=candidate_stimulus,
            response_events=responses,
            status=link_status,
            candidate_reaction_time_ms=candidate_rt,
            reason=reason,
            timing_basis=timing_basis,
        ))

    for stimulus in pending_stimuli:
        status = (
            ReactionTimeLinkStatus.INVALID_TIMESTAMP
            if stimulus.onset_s is None
            else ReactionTimeLinkStatus.MISSING_RESPONSE
        )
        links.append(EventLinkedReactionTime(
            participant_id=stimulus.participant_id,
            stimulus_event=stimulus,
            response_events=(),
            status=status,
            candidate_reaction_time_ms=None,
            reason="No unique response was recorded before the next stimulus or end of the event table.",
            timing_basis=None,
        ))

    linked_response_ids = {
        response.event_id
        for link in links
        for response in link.response_events
    }
    for event in events:
        if (
            event.event_kind is ReactionTimeEventKind.RESPONSE
            and event.event_id not in linked_response_ids
            and event.event_id not in unmatched_response_ids
        ):
            issues.append(ReactionTimeIssue(
                ReactionTimeIssueKind.UNMATCHED_RESPONSE,
                (event.event_id,),
                "Response is not part of a unique stimulus-response pairing.",
            ))

    return ReactionTimeExtraction(events, tuple(links), tuple(issues))


def evaluate_reaction_time_anomalies(
    extraction: ReactionTimeExtraction,
    *,
    config: ImprintConfig,
) -> ReactionTimeAnomalyResult:
    """Flag within-participant outliers in log RT with a modified z-score.

    Only ``MATCHED`` links with a positive finite candidate duration enter the
    calculation. Other links and extraction issues are retained in the result.
    At least three valid trials and nonzero MAD are required to estimate a
    usable score distribution. Correctness inclusion and the minimum sample
    count are explicit validated configuration settings. Neither is an
    approved IMPRINT protocol decision.
    """
    if not isinstance(extraction, ReactionTimeExtraction):
        raise TypeError("extraction must be a ReactionTimeExtraction")
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")

    participant_ids = {event.participant_id for event in extraction.events}
    if len(participant_ids) > 1:
        raise ValueError("reaction-time anomaly evaluation accepts one participant at a time")
    participant_id = next(iter(participant_ids)) if participant_ids else None
    valid_links = tuple(
        link for link in extraction.links
        if link.status is ReactionTimeLinkStatus.MATCHED
        and link.candidate_reaction_time_ms is not None
    )
    excluded_links = tuple(
        link for link in extraction.links
        if link.status is not ReactionTimeLinkStatus.MATCHED
    )
    settings = config.additional_deception_checks
    cutoff = settings.reaction_time_anomaly_modified_z_cutoff
    minimum_trials = settings.reaction_time_anomaly_minimum_valid_trials
    response_policy = settings.reaction_time_anomaly_response_policy
    if response_policy == "correct_only":
        scoring_links = tuple(
            link for link in valid_links
            if link.response_events[0].response_correct is True
        )
        policy_excluded_links = tuple(
            link for link in valid_links
            if link.response_events[0].response_correct is not True
        )
    else:
        scoring_links = valid_links
        policy_excluded_links = ()

    def insufficient(reason: str) -> ReactionTimeAnomalyResult:
        return ReactionTimeAnomalyResult(
            participant_id=participant_id,
            check=CheckResult(
                passed=False,
                measured_value=None,
                threshold=cutoff,
                reason=reason,
                status=CheckStatus.INSUFFICIENT_DATA,
            ),
            valid_candidate_count=len(valid_links),
            valid_candidate_links=valid_links,
            scored_candidates=(),
            anomalies=(),
            excluded_links=excluded_links,
            response_policy_excluded_links=policy_excluded_links,
            response_policy=response_policy,
            issues=extraction.issues,
        )

    if len(scoring_links) < minimum_trials:
        return insufficient(
            f"At least {minimum_trials} valid RT candidates are required under response policy "
            f"{response_policy!r}; {len(scoring_links)} qualify from {len(valid_links)} valid links."
        )

    reaction_times = np.asarray(
        [link.candidate_reaction_time_ms for link in scoring_links],
        dtype=np.float64,
    )
    log_reaction_times = np.log(reaction_times)
    median_log_rt = float(np.median(log_reaction_times))
    mad_log_rt = float(np.median(np.abs(log_reaction_times - median_log_rt)))
    if not math.isfinite(mad_log_rt) or mad_log_rt == 0.0:
        return insufficient(
            "Within-participant log-RT median absolute deviation is zero or invalid; "
            "anomaly scores cannot be estimated."
        )

    modified_z_scores = _MODIFIED_Z_SCALE * (log_reaction_times - median_log_rt) / mad_log_rt
    if not np.all(np.isfinite(modified_z_scores)):
        return insufficient("Log-RT anomaly scores are non-finite and cannot be evaluated safely.")
    scored: list[ScoredReactionTimeCandidate] = []
    anomalies: list[ScoredReactionTimeCandidate] = []
    for link, modified_z_score in zip(scoring_links, modified_z_scores, strict=True):
        assert link.stimulus_event is not None
        assert link.candidate_reaction_time_ms is not None
        response = link.response_events[0]
        assert link.timing_basis is not None
        scored_candidate = ScoredReactionTimeCandidate(
            stimulus_event_id=link.stimulus_event.event_id,
            response_event_id=response.event_id,
            stimulus_onset_s=link.stimulus_event.onset_s,
            response_onset_s=response.onset_s,
            reaction_time_ms=float(link.candidate_reaction_time_ms),
            response_correct=response.response_correct,
            modified_z_score=float(modified_z_score),
            timing_basis=link.timing_basis,
            stimulus_sample_index=link.stimulus_event.sample_index,
            response_sample_index=response.sample_index,
        )
        scored.append(scored_candidate)
        if abs(scored_candidate.modified_z_score) > cutoff:
            anomalies.append(scored_candidate)

    max_score = max(abs(candidate.modified_z_score) for candidate in scored)
    status = CheckStatus.DETECTED if anomalies else CheckStatus.PASSED
    check = CheckResult(
        passed=not anomalies,
        measured_value=max_score,
        threshold=cutoff,
        reason=(
            f"Flagged {len(anomalies)} of {len(scored)} RT candidates using response policy "
            f"{response_policy!r}, minimum {minimum_trials}, and within-participant "
            f"log-RT modified z-score cutoff {cutoff:g}."
        ),
        status=status,
    )
    return ReactionTimeAnomalyResult(
        participant_id=participant_id,
        check=check,
        valid_candidate_count=len(valid_links),
        valid_candidate_links=valid_links,
        scored_candidates=tuple(scored),
        anomalies=tuple(anomalies),
        excluded_links=excluded_links,
        response_policy_excluded_links=policy_excluded_links,
        response_policy=response_policy,
        issues=extraction.issues,
    )


def evaluate_initial_reaction_time_difference(
    extraction: ReactionTimeExtraction | None,
    *,
    config: ImprintConfig,
    participant_id: str | None = None,
    require_participant_identity: bool = False,
) -> InitialReactionTimeDifferenceResult:
    """Compare within-participant Probe and Irrelevance median RTs.

    This is the explicitly provisional engineering interpretation requested
    for Task 25: one unique valid response per stimulus trial, known-correct
    responses only, category-specific medians, and an absolute difference
    strictly greater than the configured 50 ms threshold. Target never enters
    either group. The group sizes are independently configured from the RT
    anomaly screen's minimum. This is not protocol approval.
    """
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")
    if extraction is not None and not isinstance(extraction, ReactionTimeExtraction):
        raise TypeError("extraction must be a ReactionTimeExtraction or None")
    if participant_id is not None and (
        not isinstance(participant_id, str) or not participant_id.strip()
    ):
        raise ValueError("participant_id must be a non-empty string or None")
    if not isinstance(require_participant_identity, bool):
        raise TypeError("require_participant_identity must be a boolean")

    settings = config.countermeasure
    threshold = float(settings.reaction_time_difference_threshold_ms)
    minimum_trials = settings.reaction_time_difference_minimum_valid_trials
    participant_ids = {event.participant_id for event in extraction.events} if extraction else set()
    actual_participant = next(iter(participant_ids)) if len(participant_ids) == 1 else None

    def result_without_measurement(
        status: CheckStatus,
        reason: str,
        *,
        excluded: tuple[ReactionTimeDifferenceExclusion, ...] = (),
        issues: tuple[ReactionTimeIssue, ...] = (),
        probe_links: tuple[EventLinkedReactionTime, ...] = (),
        irrelevance_links: tuple[EventLinkedReactionTime, ...] = (),
        result_participant_id: str | None = actual_participant,
    ) -> InitialReactionTimeDifferenceResult:
        return InitialReactionTimeDifferenceResult(
            participant_id=result_participant_id,
            check=CheckResult(
                passed=False,
                measured_value=None,
                threshold=threshold,
                reason=reason,
                status=status,
            ),
            probe_median_rt_ms=None,
            irrelevance_median_rt_ms=None,
            signed_difference_ms=None,
            absolute_difference_ms=None,
            threshold_ms=threshold,
            minimum_valid_trials=minimum_trials,
            probe_links=probe_links,
            irrelevance_links=irrelevance_links,
            excluded_links=excluded,
            issues=issues,
        )

    if extraction is None or not extraction.events:
        return result_without_measurement(
            CheckStatus.INSUFFICIENT_DATA,
            "Initial RT difference needs event-linked reaction-time data.",
        )
    if len(participant_ids) != 1:
        return result_without_measurement(
            CheckStatus.CONFIGURATION_UNRESOLVED,
            "Initial RT difference requires an extraction containing exactly one participant.",
            issues=extraction.issues,
            result_participant_id=None,
        )
    if require_participant_identity and participant_id is None:
        return result_without_measurement(
            CheckStatus.CONFIGURATION_UNRESOLVED,
            "Initial RT difference requires caller-supplied participant_id to align RT events with P300 arrays.",
            issues=extraction.issues,
        )
    if participant_id is not None and participant_id != actual_participant:
        return result_without_measurement(
            CheckStatus.CONFIGURATION_UNRESOLVED,
            f"RT participant {actual_participant!r} does not match requested participant {participant_id!r}.",
            issues=extraction.issues,
        )

    probe_links: list[EventLinkedReactionTime] = []
    irrelevance_links: list[EventLinkedReactionTime] = []
    excluded: list[ReactionTimeDifferenceExclusion] = []
    for link in extraction.links:
        stimulus = link.stimulus_event
        if link.status is not ReactionTimeLinkStatus.MATCHED:
            excluded.append(ReactionTimeDifferenceExclusion(
                link=link,
                reason=f"Pairing status {link.status.value}: {link.reason}",
            ))
            continue
        if stimulus is None:
            excluded.append(ReactionTimeDifferenceExclusion(link, "Stimulus event is unavailable."))
            continue
        if stimulus.category is EventLabel.TARGET:
            excluded.append(ReactionTimeDifferenceExclusion(link, "Target category is excluded from this comparison."))
            continue
        if stimulus.category not in (EventLabel.PROBE, EventLabel.IRRELEVANCE):
            excluded.append(ReactionTimeDifferenceExclusion(
                link,
                "Stimulus category is missing or is not Probe/Irrelevance.",
            ))
            continue
        response = link.response_events[0]
        if response.response_correct is not True:
            correctness = "unknown" if response.response_correct is None else "incorrect"
            excluded.append(ReactionTimeDifferenceExclusion(
                link,
                f"Response correctness is {correctness}; this check uses known-correct responses only.",
            ))
            continue
        if stimulus.category is EventLabel.PROBE:
            probe_links.append(link)
        else:
            irrelevance_links.append(link)

    probe_tuple = tuple(probe_links)
    irrelevance_tuple = tuple(irrelevance_links)
    excluded_tuple = tuple(excluded)
    if len(probe_tuple) < minimum_trials or len(irrelevance_tuple) < minimum_trials:
        return result_without_measurement(
            CheckStatus.INSUFFICIENT_DATA,
            (
                f"Need at least {minimum_trials} known-correct valid trials in each category; "
                f"Probe has {len(probe_tuple)}, Irrelevance has {len(irrelevance_tuple)}."
            ),
            excluded=excluded_tuple,
            issues=extraction.issues,
            probe_links=probe_tuple,
            irrelevance_links=irrelevance_tuple,
        )

    probe_median = float(np.median([
        link.candidate_reaction_time_ms for link in probe_tuple
    ]))
    irrelevance_median = float(np.median([
        link.candidate_reaction_time_ms for link in irrelevance_tuple
    ]))
    signed_difference = probe_median - irrelevance_median
    absolute_difference = abs(signed_difference)
    detected = absolute_difference > threshold
    status = CheckStatus.DETECTED if detected else CheckStatus.PASSED
    check = CheckResult(
        passed=not detected,
        measured_value=absolute_difference,
        threshold=threshold,
        reason=(
            f"Probe median RT {probe_median:g} ms minus Irrelevance median RT "
            f"{irrelevance_median:g} ms is {signed_difference:g} ms signed "
            f"({absolute_difference:g} ms absolute); strict threshold is >{threshold:g} ms "
            f"using known-correct trials only."
        ),
        status=status,
    )
    return InitialReactionTimeDifferenceResult(
        participant_id=actual_participant,
        check=check,
        probe_median_rt_ms=probe_median,
        irrelevance_median_rt_ms=irrelevance_median,
        signed_difference_ms=signed_difference,
        absolute_difference_ms=absolute_difference,
        threshold_ms=threshold,
        minimum_valid_trials=minimum_trials,
        probe_links=probe_tuple,
        irrelevance_links=irrelevance_tuple,
        excluded_links=excluded_tuple,
        issues=extraction.issues,
    )
