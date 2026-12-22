"""EOG blink screening and separate within-category waveform adjustment.

A trial counts as a blink when its EOG (eye-electrode) signal swings by more than a configured
threshold (peak-to-peak) inside a sliding window. Blink rates are then compared between the
Probe and Irrelevance categories.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import ArrayLike

from imprint.config import ImprintConfig
from imprint.core import ChannelRole, EventLabel, Recording, StimulusEvent
from imprint.processing.epoching import EEGEpoching
from imprint.processing.blink_detection import BlinkEpochDetection, BlinkStatus, detect_blink_epoch

if TYPE_CHECKING:
    from imprint.data.erp_core.source import ERPCoreStimulusEvent


@dataclass(frozen=True)
class CategoryActivity:
    """Trial values in event order, expressed in the original input units.

    `mean` is the category mean before subtraction. An absent category has
    zero rows and no mean.
    """
    category: EventLabel
    events: tuple[StimulusEvent, ...]
    mean: np.ndarray | None
    activity: np.ndarray
    average_subtracted: bool


@dataclass(frozen=True)
class EventBlinkResult:
    """Blink classification for one event; unusable trials are not negative."""

    event: StimulusEvent
    status: BlinkStatus
    maximum_peak_to_peak_uv: float | None
    windows_evaluated: int
    reason: str | None = None


@dataclass(frozen=True)
class CategoryBlinkRatio:
    """Counts and eligible-trial proportion for one CIT category."""

    category: EventLabel
    blink_positive_epochs: int
    blink_negative_epochs: int
    unusable_epochs: int
    eligible_epochs: int
    blink_proportion: float | None


@dataclass(frozen=True)
class BlinkRatioResult:
    """Per-event classifications and category summaries for one participant."""

    event_results: tuple[EventBlinkResult, ...]
    categories: tuple[CategoryBlinkRatio, ...]
    probe_minus_irrelevance_difference: float | None
    absolute_probe_irrelevance_difference: float | None
    threshold_uv: float
    ratio_difference_threshold: float

    def for_category(self, category: EventLabel) -> CategoryBlinkRatio:
        """Return the summary for one category, including Target separately."""
        return next(summary for summary in self.categories if summary.category is category)


@dataclass(frozen=True)
class ERPCoreEventBlinkResult:
    """Task 23 result retaining one source-native ERP CORE event."""

    event: ERPCoreStimulusEvent
    status: BlinkStatus
    maximum_peak_to_peak_uv: float | None
    windows_evaluated: int
    detection_interval_ms: float
    reason: str | None = None


@dataclass(frozen=True)
class ERPCoreBlinkResult:
    """Source-native Task 23 results without mapping into IMPRINT categories."""

    event_results: tuple[ERPCoreEventBlinkResult, ...]
    threshold_uv: float

    def _count_status(self, status: BlinkStatus) -> int:
        """Count the events that have the given blink status."""
        count = 0
        for result in self.event_results:
            if result.status is status:
                count += 1
        return count

    @property
    def blink_positive_epochs(self) -> int:
        return self._count_status(BlinkStatus.POSITIVE)

    @property
    def blink_negative_epochs(self) -> int:
        return self._count_status(BlinkStatus.NEGATIVE)

    @property
    def unusable_epochs(self) -> int:
        return self._count_status(BlinkStatus.UNUSABLE)

    @property
    def windows_evaluated(self) -> int:
        total = 0
        for result in self.event_results:
            total += result.windows_evaluated
        return total


def detect_erp_core_event_locked_blinks(
        recording: Recording,
        events: tuple[ERPCoreStimulusEvent, ...],
        *,
        config: ImprintConfig,
) -> ERPCoreBlinkResult:
    """Run the existing peak-to-peak detector on ERP CORE stimulus events.

    ERP CORE event durations are retained in their source metadata and define
    this adapter's stimulus-presentation interval. The shared IMPRINT
    ``session.picture_duration_ms`` remains unchanged for ordinary recordings.
    """
    if not isinstance(recording, Recording) or not isinstance(config, ImprintConfig):
        raise TypeError("Expected Recording and validated ImprintConfig")
    if not config.blink_correction.use_eye_channels:
        raise ValueError("EOG blink detection is disabled")
    _validate_erp_core_events(recording, events)

    # Resolve the source EOG montage and verify its channel roles and units.
    channel_names = _resolve_eog_blink_channel_names(recording, config)
    if channel_names is None:
        raise ValueError("ERP CORE blink montage is not configured")
    eog_indices = _eog_blink_indices(recording, channel_names)

    sampling_rate_hz = recording.sampling_rate_hz
    settings = config.blink_correction
    event_results = []
    for event in events:
        expected_onset_s = event.sample_index / sampling_rate_hz
        half_sample_s = 0.5 / sampling_rate_hz
        if abs(event.onset_time_s - expected_onset_s) > half_sample_s:
            raise ValueError(f"ERP CORE event {event.trial_id!r} onset and sample index disagree")
        metadata = dict(event.metadata)
        try:
            duration_ms = float(metadata["duration"]) * 1000.0
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"ERP CORE event {event.trial_id!r} has no numeric source duration") from exc
        if not np.isfinite(duration_ms) or duration_ms <= 0:
            raise ValueError(f"ERP CORE event {event.trial_id!r} has an invalid source duration")

        start = event.sample_index
        sample_count = int(round(duration_ms * sampling_rate_hz / 1000.0))
        end = start + sample_count
        if start < 0 or end > recording.n_samples:
            detection = BlinkEpochDetection(
                BlinkStatus.UNUSABLE, None, 0, "stimulus interval exceeds recording bounds"
            )
        else:
            signal = _eog_signal(recording.data[:, start:end], eog_indices)
            detection = detect_blink_epoch(
                signal,
                sampling_rate_hz=sampling_rate_hz,
                epoch_start_ms=0.0,
                test_start_ms=0.0,
                test_end_ms=duration_ms,
                window_duration_ms=settings.eog_blink_window_duration_ms,
                window_step_ms=settings.eog_blink_window_step_ms,
                threshold_uv=settings.eog_blink_peak_to_peak_threshold_uv,
            )
        event_results.append(ERPCoreEventBlinkResult(
            event=event,
            status=detection.status,
            maximum_peak_to_peak_uv=detection.maximum_peak_to_peak_uv,
            windows_evaluated=detection.windows_evaluated,
            detection_interval_ms=duration_ms,
            reason=detection.reason,
        ))
    return ERPCoreBlinkResult(tuple(event_results), settings.eog_blink_peak_to_peak_threshold_uv)


def _validate_participant_events(events: tuple[StimulusEvent, ...]) -> None:
    """Require unique StimulusEvent trials from a single participant."""
    if not events:
        raise ValueError("No stimulus events supplied")
    if any(not isinstance(event, StimulusEvent) for event in events):
        raise TypeError("Expected StimulusEvent values")
    if len({event.participant_id for event in events}) != 1:
        raise ValueError("Supply events for a single participant")
    if len({event.trial_id for event in events}) != len(events):
        raise ValueError("Duplicate trial identity")


def _validate_erp_core_events(recording: Recording, events: tuple[ERPCoreStimulusEvent, ...]) -> None:
    """Require ordered, unique ERP CORE events that belong to this P3 Recording."""
    from imprint.data.erp_core.source import ERPCoreStimulusEvent

    if not events or any(not isinstance(event, ERPCoreStimulusEvent) for event in events):
        raise ValueError("events must contain ERP CORE stimulus events")
    if len({event.trial_id for event in events}) != len(events):
        raise ValueError("Duplicate ERP CORE trial identity")
    if len({event.sample_index for event in events}) != len(events):
        raise ValueError("Duplicate ERP CORE event sample")
    consecutive_events = zip(events, events[1:])
    if any(current.sample_index <= previous.sample_index for previous, current in consecutive_events):
        raise ValueError("ERP CORE stimulus events must be in chronological order")

    source_metadata = recording.metadata.get("source")
    if (
        not isinstance(source_metadata, Mapping)
        or source_metadata.get("adapter") != "ERPCoreSource"
        or source_metadata.get("task") != "P3"
    ):
        raise ValueError("recording must be an ERP CORE P3 Recording")
    participant_id = source_metadata.get("participant_id")
    if any(event.participant_id != participant_id for event in events):
        raise ValueError("ERP CORE events do not match the Recording participant")


def _eog_blink_indices(recording: Recording, channel_names: tuple[str, ...]) -> list[int]:
    """Find the configured EOG channels and check their units and roles."""
    indices = []
    for name in channel_names:
        try:
            indices.append(recording.channel_names.index(name))
        except ValueError as exc:
            raise ValueError(f"Configured blink EOG channel {name!r} is missing from the recording") from exc
    for index in indices:
        channel = recording.channels[index]
        # Recording data is canonically in volts; an omitted per-channel unit
        # inherits that contract. Explicit channel metadata must still agree.
        if channel.unit is not None and channel.unit != recording.signal_unit:
            raise ValueError(
                f"Configured blink EOG channel {channel.name!r} declares unit {channel.unit!r}, "
                f"expected {recording.signal_unit!r}"
            )
    if recording.channels[indices[0]].role is not ChannelRole.EYE:
        raise ValueError("The first configured blink EOG channel must have EYE role")
    if len(indices) == 2 and recording.channels[indices[1]].role is ChannelRole.OTHER:
        raise ValueError("The negative bipolar input must have EYE or BRAIN role")
    return indices


def _eog_signal(trial: np.ndarray, eog_indices: list[int]) -> np.ndarray:
    """Return the first EOG row, minus the second when a pair is configured."""
    if len(eog_indices) == 2:
        return trial[eog_indices[0]] - trial[eog_indices[1]]
    return trial[eog_indices[0]]


def _resolve_eog_blink_channel_names(
        recording: Recording, config: ImprintConfig
) -> tuple[str, ...] | None:
    """Use an explicit config montage, then the recording source's montage."""
    channel_names = config.blink_correction.eog_blink_channel_names
    if channel_names is not None:
        return channel_names
    signal_metadata = recording.metadata.get("signal")
    if not isinstance(signal_metadata, Mapping):
        return None
    channel_names = signal_metadata.get("eog_blink_channel_names")
    if channel_names is None:
        return None
    if not isinstance(channel_names, tuple):
        raise ValueError("Recording signal.eog_blink_channel_names must be one or two channel names")
    if len(channel_names) not in (1, 2):
        raise ValueError("Recording signal.eog_blink_channel_names must be one or two channel names")
    for name in channel_names:
        if not isinstance(name, str) or not name:
            raise ValueError("Recording signal.eog_blink_channel_names must be one or two channel names")
    return channel_names


def summarize_blink_classifications(
        events: tuple[StimulusEvent, ...],
        signal_by_event_volts: Mapping[StimulusEvent, ArrayLike | None],
        *,
        sampling_rate_hz: float,
        config: ImprintConfig,
        test_start_ms: float = 0.0,
        test_end_ms: float | None = None,
        epoch_start_ms: float = 0.0,
) -> BlinkRatioResult:
    """Classify raw event-linked EOG and calculate eligible-trial ratios.

    Missing, non-finite, or out-of-bounds EOG trials are counted as unusable.
    Category averages are never subtracted before detection. The comparison is
    the signed Probe proportion minus Irrelevance proportion. The configured
    difference threshold is reported as metadata; this function makes no
    countermeasure or recognition decision and performs no Fisher test.
    """
    if not isinstance(config, ImprintConfig) or not isinstance(signal_by_event_volts, Mapping):
        raise TypeError("Expected validated ImprintConfig and event-to-EOG mapping")
    _validate_participant_events(events)
    known_events = set(events)
    for event in signal_by_event_volts:
        if event not in known_events:
            raise ValueError("Unexpected trial measurements")
    end_ms = test_end_ms
    if end_ms is None:
        end_ms = config.session.picture_duration_ms
    settings = config.blink_correction

    event_results: list[EventBlinkResult] = []
    for event in events:
        waveform = signal_by_event_volts.get(event)
        if waveform is None:
            detection = BlinkEpochDetection(BlinkStatus.UNUSABLE, None, 0, "EOG measurement unavailable")
        else:
            detection = detect_blink_epoch(
                waveform,
                sampling_rate_hz=sampling_rate_hz,
                epoch_start_ms=epoch_start_ms,
                test_start_ms=test_start_ms,
                test_end_ms=end_ms,
                window_duration_ms=settings.eog_blink_window_duration_ms,
                window_step_ms=settings.eog_blink_window_step_ms,
                threshold_uv=settings.eog_blink_peak_to_peak_threshold_uv,
            )
        event_results.append(EventBlinkResult(
            event, detection.status, detection.maximum_peak_to_peak_uv, detection.windows_evaluated, detection.reason
        ))

    category_summaries: list[CategoryBlinkRatio] = []
    for category in EventLabel:
        positive = 0
        negative = 0
        unusable = 0
        for event_result in event_results:
            if event_result.event.label is not category:
                continue
            if event_result.status is BlinkStatus.POSITIVE:
                positive += 1
            elif event_result.status is BlinkStatus.NEGATIVE:
                negative += 1
            elif event_result.status is BlinkStatus.UNUSABLE:
                unusable += 1
        eligible = positive + negative
        blink_proportion = None
        if eligible > 0:
            blink_proportion = positive / eligible
        category_summaries.append(CategoryBlinkRatio(
            category=category,
            blink_positive_epochs=positive,
            blink_negative_epochs=negative,
            unusable_epochs=unusable,
            eligible_epochs=eligible,
            blink_proportion=blink_proportion,
        ))

    probe = None
    irrelevance = None
    for summary in category_summaries:
        if summary.category is EventLabel.PROBE:
            probe = summary.blink_proportion
        elif summary.category is EventLabel.IRRELEVANCE:
            irrelevance = summary.blink_proportion
    difference = None
    absolute_difference = None
    if probe is not None and irrelevance is not None:
        difference = probe - irrelevance
        absolute_difference = abs(difference)
    return BlinkRatioResult(
        event_results=tuple(event_results),
        categories=tuple(category_summaries),
        probe_minus_irrelevance_difference=difference,
        absolute_probe_irrelevance_difference=absolute_difference,
        threshold_uv=settings.eog_blink_peak_to_peak_threshold_uv,
        ratio_difference_threshold=settings.blink_ratio_difference_threshold,
    )


def detect_event_locked_blinks(recording: Recording, *, config: ImprintConfig) -> BlinkRatioResult:
    """Detect blinks from original ocular channels in a Recording.

    The first configured channel is the positive input and must have EYE role.
    A second channel, when configured, is subtracted from the first. This lets
    an acquisition define a bipolar VEOG explicitly without guessing its
    montage. Pass the pre-regression recording when the second channel has
    BRAIN role, because Task 22 changes brain rows. An EYE-only channel or
    pair can also be read after regression because Task 22 preserves all
    original EYE rows. Detection occurs before category means are
    calculated or subtracted. Trials whose configured stimulus test interval
    crosses recording bounds are retained as unusable classifications instead
    of aborting the category summary.
    """
    if not isinstance(recording, Recording) or not isinstance(config, ImprintConfig):
        raise TypeError("Expected Recording and validated ImprintConfig")
    if not config.blink_correction.use_eye_channels:
        raise ValueError("EOG blink detection is disabled")
    if not recording.events:
        raise ValueError("Recording contains no stimulus events")
    channel_names = _resolve_eog_blink_channel_names(recording, config)
    if channel_names is None:
        raise ValueError(
            "Configure blink_correction.eog_blink_channel_names or provide the source montage in Recording metadata"
        )
    eog_indices = _eog_blink_indices(recording, channel_names)

    sampling_rate_hz = recording.sampling_rate_hz
    # Blink screening uses the picture interval only. The longer P300 epoch
    # must not make a complete blink interval unusable near a recording edge.
    test_start_ms = 0.0
    test_end_ms = config.session.picture_duration_ms
    start_offset = int(round(test_start_ms * sampling_rate_hz / 1000.0))
    end_offset = int(round(test_end_ms * sampling_rate_hz / 1000.0))
    signal_by_event: dict[StimulusEvent, np.ndarray | None] = {}
    for event in recording.events:
        start = event.sample_index + start_offset
        end = event.sample_index + end_offset
        if start < 0 or end > recording.n_samples:
            signal_by_event[event] = None
            continue
        signal_by_event[event] = _eog_signal(recording.data[:, start:end], eog_indices)
    return summarize_blink_classifications(
        recording.events,
        signal_by_event,
        sampling_rate_hz=sampling_rate_hz,
        config=config,
        test_start_ms=0.0,
        test_end_ms=(end_offset - start_offset) * 1000.0 / sampling_rate_hz,
        epoch_start_ms=0.0,
    )


def adjust_blink_activity(
        events: tuple[StimulusEvent, ...],
        activity_by_event: Mapping[StimulusEvent, ArrayLike],
        *,
        config: ImprintConfig,
) -> tuple[CategoryActivity, ...]:
    """Adjust complete, equally shaped trial observations in their original units.

    A scalar is one supplied observation. For waveforms, average across trials
    independently at each channel and latency. Missing trials require an
    explicit upstream eligibility decision. Zero is a valid observation.
    Averaging centered scalar values gives zero up to rounding and cannot
    estimate the proportion of blink-positive trials.
    """
    if not isinstance(config, ImprintConfig) or not isinstance(activity_by_event, Mapping):
        raise TypeError("Expected validated ImprintConfig and an event-to-activity mapping")
    _validate_participant_events(events)
    for event in events:
        if event not in activity_by_event:
            raise ValueError("Missing or unexpected trial measurements")
    known_events = set(events)
    for event in activity_by_event:
        if event not in known_events:
            raise ValueError("Missing or unexpected trial measurements")

    observations = []
    for event in events:
        value = np.asarray(activity_by_event[event])
        if value.dtype.kind not in "iuf":
            raise ValueError(f"Expected finite real activity for trial {event.trial_id}")
        if not value.size:
            raise ValueError(f"Expected finite real activity for trial {event.trial_id}")
        if not np.isfinite(value).all():
            raise ValueError(f"Expected finite real activity for trial {event.trial_id}")
        observations.append(value)
    expected_shape = observations[0].shape
    for observation in observations:
        if observation.shape != expected_shape:
            raise ValueError("Trial activity shapes must agree")

    data = np.stack(observations).astype(np.float64)
    subtract = config.blink_correction.remove_category_average_response
    results: list[CategoryActivity] = []
    for label in EventLabel:
        trial_indices = []
        category_events = []
        for index, event in enumerate(events):
            if event.label is label:
                trial_indices.append(index)
                category_events.append(event)
        values = data[trial_indices]
        mean = None
        if trial_indices:
            with np.errstate(over="raise", invalid="raise"):
                mean = np.asarray(values.mean(axis=0))
                if subtract:
                    values -= mean
            mean.setflags(write=False)
        values.setflags(write=False)
        results.append(CategoryActivity(label, tuple(category_events), mean, values, subtract))
    return tuple(results)


def adjust_event_locked_eog(recording: Recording, *, config: ImprintConfig) -> tuple[CategoryActivity, ...]:
    """Use the EYE rows preserved by Task 22, in recording order and volts.

    Each trial contains (eye channels, epoch samples) using the existing
    epoch settings. Task 22 subtracts the estimated EOG contribution from
    brain channels and passes the original EYE signals through. Extracting
    and centering those waveforms does not detect blinks.
    """
    if not isinstance(recording, Recording) or not isinstance(config, ImprintConfig):
        raise TypeError("Expected Recording and validated ImprintConfig")
    eyes = []
    for index, channel in enumerate(recording.channels):
        if channel.role is ChannelRole.EYE:
            eyes.append(index)
    if not config.blink_correction.use_eye_channels or not eyes:
        raise ValueError("EOG measurements unavailable")
    epochs = EEGEpoching(config.epoching).transform(recording)
    activity = {}
    for event, trial in zip(epochs.events, epochs.data, strict=True):
        activity[event] = trial[eyes]
    return adjust_blink_activity(epochs.events, activity, config=config)