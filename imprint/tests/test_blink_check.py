"""Tests for the check that compares blinks on Probe and Irrelevance pictures."""

from dataclasses import replace

import numpy as np
import pytest

from imprint.analysis.blink_check import check_blinks
from imprint.analysis.results import CheckStatus
from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, Recording, StimulusEvent

CHANNELS = (
    ChannelInfo("Pz", ChannelRole.BRAIN),
    ChannelInfo("EYE_HORIZONTAL", ChannelRole.EYE),
    ChannelInfo("EYE_VERTICAL", ChannelRole.EYE),
)
VERTICAL = 2


def make_recording(probe=(0, 80), irrelevance=(0, 320), target=(0, 80), height_v=200e-6):
    """One picture per second at 250 Hz. Each pair is (pictures with a blink, all pictures)."""
    groups = (
        (EventLabel.PROBE, probe), (EventLabel.IRRELEVANCE, irrelevance), (EventLabel.TARGET, target),
    )
    pictures = [(label, i < blinks) for label, (blinks, total) in groups for i in range(total)]
    data = np.zeros((3, (len(pictures) + 2) * 250))
    events = []
    for index, (label, blink) in enumerate(pictures):
        start = (index + 1) * 250
        events.append(StimulusEvent(
            participant_id="P001", trial_id=f"trial-{index}", stimulus_id="stimulus-1",
            block_id="block-1", label=label, onset_time_s=float(index + 1), sample_index=start,
        ))
        if blink:
            data[VERTICAL, start + 25:start + 35] = height_v
    return Recording(data, 250.0, CHANNELS, tuple(events))


def test_more_blinks_on_probe_are_detected():
    result = check_blinks(make_recording(probe=(48, 80), irrelevance=(32, 320)), load_config())

    assert result.status is CheckStatus.DETECTED
    assert result.passed is False
    assert result.measured_value == pytest.approx(0.60 - 0.10)
    assert result.threshold == pytest.approx(0.10)
    assert "48 of 80 Probe" in result.reason
    assert "32 of 320 Irrelevance" in result.reason


@pytest.mark.parametrize("probe, irrelevance", [
    ((0, 80), (0, 320)),    # no blinks
    ((48, 80), (192, 320)),  # the same share everywhere
    ((8, 80), (192, 320)),  # fewer on Probe
    ((8, 80), (0, 320)),    # significant, but the difference is exactly 0.10
    ((3, 10), (1, 10)),     # difference above 0.10, but not significant
])
def test_other_blinking_passes(probe, irrelevance):
    result = check_blinks(make_recording(probe, irrelevance), load_config())
    assert result.status is CheckStatus.PASSED
    assert result.passed is True


def test_target_blinks_are_ignored():
    result = check_blinks(make_recording(target=(80, 80)), load_config())
    assert result.status is CheckStatus.PASSED


@pytest.mark.parametrize("height_v, share", [(100e-6, 0.0), (101e-6, 1.0)])
def test_a_blink_must_be_above_the_threshold(height_v, share):
    result = check_blinks(make_recording(probe=(80, 80), height_v=height_v), load_config())
    assert result.measured_value == share


def _one_picture_shape(shape):
    """Put the same eye trace on every Probe picture."""
    recording = make_recording()
    data = recording.data.copy()
    for event in recording.events[:80]:
        data[VERTICAL, event.sample_index:event.sample_index + 250] = shape
    return replace(recording, data=data)


def test_slow_drift_is_not_a_blink():
    # 200 uV over 300 ms, but only about 67 uV inside any 100 ms window.
    drift = np.minimum(np.arange(250) / 75, 1) * 200e-6
    assert check_blinks(_one_picture_shape(drift), load_config()).measured_value == 0.0


@pytest.mark.parametrize("time_ms, sample, share", [
    (1000, 150, 1.0),  # 600 ms after the picture, when most blinks come
    (1000, 249, 1.0),
    (300, 74, 1.0),
    (300, 75, 0.0),
])
def test_only_the_configured_time_after_a_picture_counts(time_ms, sample, share):
    trace = np.zeros(250)
    trace[sample] = 200e-6
    config = load_config(overrides={"blink_check": {"time_after_picture_ms": time_ms}})
    assert check_blinks(_one_picture_shape(trace), config).measured_value == share


def test_two_channels_are_read_as_first_minus_second():
    recording = make_recording(probe=(80, 80))
    data = recording.data.copy()
    data[0] = data[VERTICAL]  # the same signal on both channels cancels out
    config = load_config(overrides={"blink_check": {"channels": ["EYE_VERTICAL", "Pz"]}})
    assert check_blinks(recording, config).measured_value == 1.0
    assert check_blinks(replace(recording, data=data), config).measured_value == 0.0


@pytest.mark.parametrize("probe, irrelevance", [((9, 9), (0, 320)), ((80, 80), (0, 9)), ((0, 0), (0, 0))])
def test_too_few_pictures_give_no_result(probe, irrelevance):
    result = check_blinks(make_recording(probe, irrelevance), load_config())
    assert result.status is CheckStatus.INSUFFICIENT_DATA
    assert result.passed is False
    assert result.measured_value is None


def test_a_picture_past_the_end_of_the_recording_is_not_counted():
    recording = make_recording(probe=(0, 10), irrelevance=(0, 10), target=(0, 0))
    last = recording.events[-1]
    cut = replace(recording, data=recording.data[:, :last.sample_index + 74].copy())
    result = check_blinks(cut, load_config())
    assert result.status is CheckStatus.INSUFFICIENT_DATA
    assert "9 Irrelevance" in result.reason


def test_a_missing_eye_channel_gives_no_result():
    config = load_config(overrides={"blink_check": {"channels": ["VEOG"]}})
    result = check_blinks(make_recording(), config)
    assert result.status is CheckStatus.INSUFFICIENT_DATA
    assert "VEOG" in result.reason


def test_the_first_channel_must_be_an_eye_channel():
    config = load_config(overrides={"blink_check": {"channels": ["Pz"]}})
    with pytest.raises(ValueError, match="must be an eye channel"):
        check_blinks(make_recording(), config)
