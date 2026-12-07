from dataclasses import replace

import numpy as np
import pytest

from imprint.analysis.blink import adjust_blink_activity, adjust_event_locked_eog
from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, Recording, StimulusEvent
from imprint.processing.eog_regression import EOGRegression


P, I, T = EventLabel.PROBE, EventLabel.IRRELEVANCE, EventLabel.TARGET
EVENTS = tuple(StimulusEvent("p1", str(i), "block", label, float(i+1), 10*(i+1))
               for i, label in enumerate((P, I, T, I, P)))
VALUES = dict(zip(EVENTS, [0., 10., 100., 18., 4.], strict=True))


@pytest.mark.parametrize("subtract", [True, False])
def test_category_adjustment(subtract):
    config = load_config(overrides={"blink_correction": {"remove_category_average_response": subtract}})
    for measurements in (VALUES, dict(reversed(list(VALUES.items())))):
        result = {r.category: r for r in adjust_blink_activity(EVENTS, measurements, config=config)}
        for label, mean, adjusted, raw in (
            (P, 2, [-2, 2], [0, 4]), (I, 14, [-4, 4], [10, 18]), (T, 100, [0], [100])
        ):
            assert result[label].mean == mean
            assert result[label].average_subtracted is subtract
            np.testing.assert_array_equal(result[label].activity, adjusted if subtract else raw)
            assert result[label].events == tuple(e for e in EVENTS if e.label is label)


@pytest.mark.parametrize("invalid", [None, np.nan, np.inf, True, [], "1", [1., 2.]])
def test_invalid_measurement(invalid):
    with pytest.raises(ValueError):
        adjust_blink_activity(EVENTS, {**VALUES, EVENTS[0]: invalid}, config=load_config())


def test_missing_trials_and_empty_categories():
    with pytest.raises(ValueError, match="Missing"):
        adjust_blink_activity(EVENTS, {}, config=load_config())
    with pytest.raises(ValueError, match="No stimulus"):
        adjust_blink_activity((), {}, config=load_config())
    results = adjust_blink_activity(EVENTS[:1], {EVENTS[0]: 0}, config=load_config())
    for result in results:
        if result.category != P:
            assert result.mean is None and result.events == () and result.activity.size == 0


@pytest.mark.parametrize("subtract", [True, False])
def test_category_waveforms_use_eyes_from_corrected_recording(subtract):
    config = load_config(overrides={"blink_correction": {"remove_category_average_response": subtract}})
    eye = np.arange(80) * 1e-6
    channels = (ChannelInfo("brain", ChannelRole.BRAIN), ChannelInfo("eye", ChannelRole.EYE))
    target = Recording(np.stack([3*eye, eye]), 10, channels, EVENTS,
                       {"participant_id": "p1", "session_id": "s", "recording_id": "target"})
    cal = replace(target, data=target.data[:, :8].copy(), events=(),
                  metadata={**target.metadata, "recording_id": "cal"})
    corrected = EOGRegression.fit(cal, config=config).transform(target)
    np.testing.assert_array_equal(corrected.data[1], target.data[1])
    for result in adjust_event_locked_eog(corrected, config=config):
        events = tuple(event for event in EVENTS if event.label is result.category)
        expected = np.stack([eye[event.sample_index - 2:event.sample_index + 15] for event in events])
        expected = expected[:, None, :]
        mean = expected.mean(axis=0)
        assert result.events == events
        assert result.average_subtracted is subtract
        np.testing.assert_allclose(result.mean, mean)
        np.testing.assert_allclose(result.activity, expected - mean if subtract else expected)


@pytest.mark.parametrize("use_eye_channels", [True, False])
def test_waveform_extraction_requires_available_enabled_eog(use_eye_channels):
    config = load_config(overrides={"blink_correction": {"use_eye_channels": use_eye_channels}})
    role = ChannelRole.BRAIN if use_eye_channels else ChannelRole.EYE
    recording = Recording(np.ones((1, 80)), 10, (ChannelInfo("signal", role),), EVENTS)
    with pytest.raises(ValueError, match="EOG measurements unavailable"):
        adjust_event_locked_eog(recording, config=config)
