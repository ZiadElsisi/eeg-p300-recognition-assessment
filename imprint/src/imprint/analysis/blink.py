"""EOG blink screening and separate within-category waveform adjustment."""

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from imprint.config import ImprintConfig
from imprint.core import ChannelRole, EventLabel, Recording, StimulusEvent
from imprint.processing.epoching import EEGEpoching
from imprint.processing.blink_detection import (
    BlinkEpochDetection,
    BlinkStatus,
    detect_blink_epoch,
)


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
    if not events:
        raise ValueError("No stimulus events supplied")
    if any(not isinstance(event, StimulusEvent) for event in events):
        raise TypeError("Expected StimulusEvent values")
    if len({event.participant_id for event in events}) != 1:
        raise ValueError("Supply events for a single participant")
    if len({event.trial_id for event in events}) != len(events):
        raise ValueError("Duplicate trial identity")
    if set(signal_by_event_volts).difference(events):
        raise ValueError("Unexpected trial measurements")
    end_ms = config.session.picture_duration_ms if test_end_ms is None else test_end_ms
    settings = config.blink_correction

    detected: list[EventBlinkResult] = []
    for event in events:
        waveform = signal_by_event_volts.get(event)
        if waveform is None:
            result = BlinkEpochDetection(BlinkStatus.UNUSABLE, None, 0, "EOG measurement unavailable")
        else:
            result = detect_blink_epoch(
                waveform,
                sampling_rate_hz=sampling_rate_hz,
                epoch_start_ms=epoch_start_ms,
                test_start_ms=test_start_ms,
                test_end_ms=end_ms,
                window_duration_ms=settings.eog_blink_window_duration_ms,
                window_step_ms=settings.eog_blink_window_step_ms,
                threshold_uv=settings.eog_blink_peak_to_peak_threshold_uv,
            )
        detected.append(EventBlinkResult(
            event, result.status, result.maximum_peak_to_peak_uv, result.windows_evaluated, result.reason
        ))

    category_summaries = []
    for category in EventLabel:
        states = [result.status for result in detected if result.event.label is category]
        positive = states.count(BlinkStatus.POSITIVE)
        negative = states.count(BlinkStatus.NEGATIVE)
        unusable = states.count(BlinkStatus.UNUSABLE)
        eligible = positive + negative
        category_summaries.append(CategoryBlinkRatio(
            category=category,
            blink_positive_epochs=positive,
            blink_negative_epochs=negative,
            unusable_epochs=unusable,
            eligible_epochs=eligible,
            blink_proportion=(positive / eligible if eligible else None),
        ))

    by_category = {summary.category: summary for summary in category_summaries}
    probe = by_category[EventLabel.PROBE].blink_proportion
    irrelevance = by_category[EventLabel.IRRELEVANCE].blink_proportion
    difference = probe - irrelevance if probe is not None and irrelevance is not None else None
    absolute_difference = abs(difference) if difference is not None else None
    return BlinkRatioResult(
        event_results=tuple(detected),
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
    channel_names = config.blink_correction.eog_blink_channel_names
    if channel_names is None:
        raise ValueError("Configure blink_correction.eog_blink_channel_names after confirming the EOG montage")
    indices = []
    for name in channel_names:
        try:
            index = recording.channel_names.index(name)
        except ValueError as exc:
            raise ValueError(f"Configured blink EOG channel {name!r} is missing from the recording") from exc
        indices.append(index)
    if recording.channels[indices[0]].role is not ChannelRole.EYE:
        raise ValueError("The first configured blink EOG channel must have EYE role")
    if len(indices) == 2 and recording.channels[indices[1]].role is ChannelRole.OTHER:
        raise ValueError("The negative bipolar input must have EYE or BRAIN role")

    sampling_rate_hz = recording.sampling_rate_hz
    # Blink screening uses only the stimulus-relative test interval. Requiring
    # the full P300 analysis epoch here would incorrectly mark an otherwise
    # complete EOG test interval unusable near the start/end of a recording.
    test_start_ms = 0.0
    test_end_ms = config.session.picture_duration_ms
    start_offset = int(round(test_start_ms * sampling_rate_hz / 1000.0))
    end_offset = int(round(test_end_ms * sampling_rate_hz / 1000.0))
    signal_by_event = {}
    for event in recording.events:
        start = event.sample_index + start_offset
        end = event.sample_index + end_offset
        if start < 0 or end > recording.n_samples:
            signal_by_event[event] = None
            continue
        trial = recording.data[:, start:end]
        signal = trial[indices[0]]
        if len(indices) == 2:
            signal = signal - trial[indices[1]]
        signal_by_event[event] = signal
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
    if not events:
        raise ValueError("No stimulus events supplied")
    if any(not isinstance(event, StimulusEvent) for event in events):
        raise TypeError("Expected StimulusEvent values")
    if len({event.participant_id for event in events}) != 1:
        raise ValueError("Supply events for a single participant")
    if len({event.trial_id for event in events}) != len(events):
        raise ValueError("Duplicate trial identity")
    if set(events) != set(activity_by_event):
        raise ValueError("Missing or unexpected trial measurements")

    observations = []
    for event in events:
        value = np.asarray(activity_by_event[event])
        if value.dtype.kind not in "iuf" or not value.size or not np.isfinite(value).all():
            raise ValueError(f"Expected finite real activity for trial {event.trial_id}")
        observations.append(value)
    if any(value.shape != observations[0].shape for value in observations):
        raise ValueError("Trial activity shapes must agree")

    data = np.stack(observations).astype(np.float64)
    subtract = config.blink_correction.remove_category_average_response
    results = []
    for label in EventLabel:
        indices = [i for i, event in enumerate(events) if event.label is label]
        values = data[indices]
        mean = None
        if indices:
            with np.errstate(over="raise", invalid="raise"):
                mean = np.asarray(values.mean(axis=0))
                if subtract:
                    values -= mean
            mean.setflags(write=False)
        values.setflags(write=False)
        results.append(CategoryActivity(label, tuple(events[i] for i in indices), mean, values, subtract))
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
    eyes = [i for i, channel in enumerate(recording.channels) if channel.role is ChannelRole.EYE]
    if not config.blink_correction.use_eye_channels or not eyes:
        raise ValueError("EOG measurements unavailable")
    epochs = EEGEpoching(config.epoching).transform(recording)
    activity = {event: trial[eyes] for event, trial in zip(epochs.events, epochs.data, strict=True)}
    return adjust_blink_activity(epochs.events, activity, config=config)
