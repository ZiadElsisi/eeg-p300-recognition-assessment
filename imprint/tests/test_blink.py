from dataclasses import replace

import numpy as np
import pytest

from imprint.analysis.blink import adjust_blink_activity, adjust_event_locked_eog
from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, Recording, StimulusEvent
from imprint.processing.eog_regression import EOGRegression


PROBE = EventLabel.PROBE
IRRELEVANCE = EventLabel.IRRELEVANCE
TARGET = EventLabel.TARGET

SAMPLING_RATE_HZ = 10

# Five trials, in this order: Probe, Irrelevance, Target, Irrelevance, Probe.
# Each event is: participant, trial id, block, label, onset time (seconds), sample index.
EVENTS = tuple(
    StimulusEvent("p1", str(index), "block", label, float(index + 1), SAMPLING_RATE_HZ * (index + 1))
    for index, label in enumerate((PROBE, IRRELEVANCE, TARGET, IRRELEVANCE, PROBE))
)

# One measurement per trial, in the same order as EVENTS.
MEASUREMENTS = dict(zip(EVENTS, [0.0, 10.0, 100.0, 18.0, 4.0], strict=True))

# Expected result per category: (mean, raw values, values after subtracting the mean).
# Probe = trials 0 and 4, Irrelevance = trials 1 and 3, Target = trial 2.
EXPECTED = {
    PROBE: (2, [0, 4], [-2, 2]),
    IRRELEVANCE: (14, [10, 18], [-4, 4]),
    TARGET: (100, [100], [0]),
}


def _blink_config(**blink_settings):
    """The default config with some blink_correction settings changed."""
    return load_config(overrides={"blink_correction": blink_settings})


@pytest.mark.parametrize("subtract", [True, False])
def test_category_adjustment(subtract):
    config = _blink_config(remove_category_average_response=subtract)
    original_order = MEASUREMENTS
    reversed_order = dict(reversed(list(MEASUREMENTS.items())))

    # The result must not depend on the order the measurements are given in.
    for measurements in (original_order, reversed_order):
        results = adjust_blink_activity(EVENTS, measurements, config=config)
        by_category = {result.category: result for result in results}

        for category, (mean, raw, centered) in EXPECTED.items():
            result = by_category[category]
            assert result.mean == mean
            assert result.average_subtracted is subtract
            np.testing.assert_array_equal(result.activity, centered if subtract else raw)
            assert result.events == tuple(event for event in EVENTS if event.label is category)


# Values that are not a single finite real number must be rejected.
@pytest.mark.parametrize("invalid", [None, np.nan, np.inf, True, [], "1", [1.0, 2.0]])
def test_invalid_measurement(invalid):
    measurements = {**MEASUREMENTS, EVENTS[0]: invalid}
    with pytest.raises(ValueError):
        adjust_blink_activity(EVENTS, measurements, config=load_config())


def test_missing_trials_and_empty_categories():
    config = load_config()

    # Events were given but no measurements.
    with pytest.raises(ValueError, match="Missing"):
        adjust_blink_activity(EVENTS, {}, config=config)

    # No events at all.
    with pytest.raises(ValueError, match="No stimulus"):
        adjust_blink_activity((), {}, config=config)

    # A single Probe trial: the Irrelevance and Target categories come back empty.
    results = adjust_blink_activity(EVENTS[:1], {EVENTS[0]: 0}, config=config)
    for result in results:
        if result.category != PROBE:
            assert result.mean is None
            assert result.events == ()
            assert result.activity.size == 0


@pytest.mark.parametrize("subtract", [True, False])
def test_category_waveforms_use_eyes_from_corrected_recording(subtract):
    config = _blink_config(remove_category_average_response=subtract)

    # Synthetic signals: the eye channel is a ramp and the brain channel is 3 times the eye channel.
    eye = np.arange(80) * 1e-6
    channels = (ChannelInfo("brain", ChannelRole.BRAIN), ChannelInfo("eye", ChannelRole.EYE))
    metadata = {"participant_id": "p1", "session_id": "s", "recording_id": "target"}
    target = Recording(np.stack([3 * eye, eye]), SAMPLING_RATE_HZ, channels, EVENTS, metadata)
    calibration = replace(
        target,
        data=target.data[:, :8].copy(),
        events=(),
        metadata={**target.metadata, "recording_id": "cal"},
    )

    # The EOG regression only changes the brain channel; the eye channel must pass through untouched.
    corrected = EOGRegression.fit(calibration, config=config).transform(target)
    np.testing.assert_array_equal(corrected.data[1], target.data[1])

    for result in adjust_event_locked_eog(corrected, config=config):
        events = tuple(event for event in EVENTS if event.label is result.category)
        # Each trial is the eye signal from 2 samples before to 15 samples after its event,
        # shaped (trials, 1 channel, samples).
        expected = np.stack([eye[event.sample_index - 2 : event.sample_index + 15] for event in events])
        expected = expected[:, None, :]
        mean = expected.mean(axis=0)

        assert result.events == events
        assert result.average_subtracted is subtract
        np.testing.assert_allclose(result.mean, mean)
        np.testing.assert_allclose(result.activity, expected - mean if subtract else expected)


@pytest.mark.parametrize("use_eye_channels", [True, False])
def test_waveform_extraction_requires_available_enabled_eog(use_eye_channels):
    config = _blink_config(use_eye_channels=use_eye_channels)

    # True: eye channels are enabled but the recording has none.
    # False: the recording has an eye channel but using eye channels is disabled.
    role = ChannelRole.BRAIN if use_eye_channels else ChannelRole.EYE
    channels = (ChannelInfo("signal", role),)
    recording = Recording(np.ones((1, 80)), SAMPLING_RATE_HZ, channels, EVENTS)

    with pytest.raises(ValueError, match="EOG measurements unavailable"):
        adjust_event_locked_eog(recording, config=config)