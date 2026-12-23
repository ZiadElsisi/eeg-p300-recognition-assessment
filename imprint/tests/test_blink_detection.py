import numpy as np
import pytest

from imprint.analysis.blink import (
    detect_event_locked_blinks,
    summarize_blink_classifications,
)
from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, Recording, StimulusEvent
from imprint.processing.blink_detection import BlinkStatus, detect_blink_epoch


def event(trial: str, label: EventLabel, onset: float, rate: int = 250) -> StimulusEvent:
    return StimulusEvent("p1", trial, "b1", label, onset, round(onset * rate))


def test_moving_window_detects_bipolar_polarity_independent_peak_to_peak_in_volts():
    fs = 250
    signal = np.zeros(425)
    # The epoch begins at -200 ms; this 120 uV step lies at 40-140 ms post event.
    signal[60:85] = 120e-6
    result = detect_blink_epoch(
        signal,
        sampling_rate_hz=fs,
        epoch_start_ms=-200,
        test_start_ms=0,
        test_end_ms=300,
        window_duration_ms=100,
        window_step_ms=25,
        threshold_uv=100,
    )
    assert result.status is BlinkStatus.POSITIVE
    assert result.maximum_peak_to_peak_uv == pytest.approx(120)
    assert result.windows_evaluated == 10

    inverted = detect_blink_epoch(
        -signal,
        sampling_rate_hz=fs,
        epoch_start_ms=-200,
        test_start_ms=0,
        test_end_ms=300,
        window_duration_ms=100,
        window_step_ms=25,
        threshold_uv=100,
    )
    assert inverted.status is BlinkStatus.POSITIVE
    assert inverted.maximum_peak_to_peak_uv == pytest.approx(120)


def test_threshold_is_strict_and_uses_the_actual_sampling_frequency():
    signal = np.zeros(250)
    signal[1] = 100e-6
    result = detect_blink_epoch(
        signal,
        sampling_rate_hz=250,
        test_start_ms=0,
        test_end_ms=1000,
        window_duration_ms=100,
        window_step_ms=100,
        threshold_uv=100,
    )
    assert result.status is BlinkStatus.NEGATIVE
    assert result.windows_evaluated == 10
    assert result.maximum_peak_to_peak_uv == pytest.approx(100)


def test_integer_voltage_signal_does_not_overflow_peak_to_peak_calculation():
    signal = np.zeros(100, dtype=np.int64)
    signal[10] = np.iinfo(np.int64).max
    signal[11] = np.iinfo(np.int64).min
    result = detect_blink_epoch(
        signal,
        sampling_rate_hz=100,
        test_start_ms=0,
        test_end_ms=1000,
        window_duration_ms=100,
        window_step_ms=100,
        threshold_uv=100,
    )
    assert result.status is BlinkStatus.POSITIVE
    assert result.maximum_peak_to_peak_uv == pytest.approx((2**64 - 1) * 1e6)


def test_overflowing_peak_to_peak_is_unusable():
    signal = np.zeros(100)
    signal[10] = np.finfo(np.float64).max
    signal[11] = -np.finfo(np.float64).max
    result = detect_blink_epoch(
        signal,
        sampling_rate_hz=100,
        test_start_ms=0,
        test_end_ms=1000,
        window_duration_ms=100,
        window_step_ms=100,
        threshold_uv=100,
    )
    assert result.status is BlinkStatus.UNUSABLE
    assert result.maximum_peak_to_peak_uv is None
    assert result.reason == "non-finite peak-to-peak value"


@pytest.mark.parametrize(
    ("signal", "end_ms", "window_ms", "reason"),
    [
        (np.array([0.0, np.nan, 0.0]), 100, 50, "non-finite"),
        (np.zeros(8), 100, 50, "exceeds epoch"),
        (np.zeros(10), 25, 50, "shorter than one window"),
    ],
)
def test_unusable_signal_or_interval_is_not_counted_as_negative(signal, end_ms, window_ms, reason):
    result = detect_blink_epoch(
        signal,
        sampling_rate_hz=100,
        test_start_ms=0,
        test_end_ms=end_ms,
        window_duration_ms=window_ms,
        window_step_ms=25,
        threshold_uv=100,
    )
    assert result.status is BlinkStatus.UNUSABLE
    assert reason in result.reason


def test_invalid_shapes_and_parameters_are_rejected():
    with pytest.raises(ValueError, match="one-dimensional"):
        detect_blink_epoch(np.zeros((2, 5)), sampling_rate_hz=100, test_start_ms=0,
                           test_end_ms=100, window_duration_ms=50, window_step_ms=25,
                           threshold_uv=100)
    with pytest.raises(ValueError, match="must not exceed"):
        detect_blink_epoch(np.zeros(100), sampling_rate_hz=100, test_start_ms=0,
                           test_end_ms=100, window_duration_ms=50, window_step_ms=60,
                           threshold_uv=100)


def test_category_counts_exclude_unusable_epochs_and_keep_target_separate():
    events = (
        event("p0", EventLabel.PROBE, 1),
        event("i0", EventLabel.IRRELEVANCE, 2),
        event("t0", EventLabel.TARGET, 3),
        event("i1", EventLabel.IRRELEVANCE, 4),
        event("p1", EventLabel.PROBE, 5),
    )
    config = load_config()
    signals = {
        events[0]: np.r_[np.zeros(25), np.full(25, 120e-6), np.zeros(25)],
        events[1]: np.zeros(75),
        events[2]: None,
        events[3]: np.r_[np.zeros(25), np.full(25, 120e-6), np.zeros(25)],
        # Missing p1 measurement is unusable, not an implicit negative.
    }
    result = summarize_blink_classifications(
        events,
        signals,
        sampling_rate_hz=250,
        config=config,
        test_end_ms=300,
    )
    probe = result.for_category(EventLabel.PROBE)
    irrelevance = result.for_category(EventLabel.IRRELEVANCE)
    target = result.for_category(EventLabel.TARGET)
    assert (probe.blink_positive_epochs, probe.blink_negative_epochs, probe.unusable_epochs) == (1, 0, 1)
    assert (probe.eligible_epochs, probe.blink_proportion) == (1, 1.0)
    assert (irrelevance.blink_positive_epochs, irrelevance.blink_negative_epochs, irrelevance.unusable_epochs) == (1, 1, 0)
    assert irrelevance.blink_proportion == pytest.approx(0.5)
    assert (target.blink_positive_epochs, target.blink_negative_epochs, target.unusable_epochs) == (0, 0, 1)
    assert target.eligible_epochs == 0 and target.blink_proportion is None
    assert result.probe_minus_irrelevance_difference == pytest.approx(0.5)
    assert result.absolute_probe_irrelevance_difference == pytest.approx(0.5)
    assert result.ratio_difference_threshold == pytest.approx(0.10)
    assert config.blink_correction.blink_ratio_difference_threshold == pytest.approx(0.10)


def test_empty_category_has_undefined_proportion_and_difference():
    first = event("p0", EventLabel.PROBE, 1)
    result = summarize_blink_classifications(
        (first,),
        {first: np.zeros(75)},
        sampling_rate_hz=250,
        config=load_config(),
    )
    assert result.for_category(EventLabel.IRRELEVANCE).blink_proportion is None
    assert result.probe_minus_irrelevance_difference is None
    assert result.ratio_difference_threshold == pytest.approx(0.10)


def test_probe_minus_irrelevance_difference_is_signed():
    probe = event("p0", EventLabel.PROBE, 1)
    irrelevance = event("i0", EventLabel.IRRELEVANCE, 2)
    result = summarize_blink_classifications(
        (probe, irrelevance),
        {probe: np.zeros(75), irrelevance: np.r_[np.zeros(25), np.full(25, 120e-6), np.zeros(25)]},
        sampling_rate_hz=250,
        config=load_config(),
    )
    assert result.probe_minus_irrelevance_difference == pytest.approx(-1.0)
    assert result.absolute_probe_irrelevance_difference == pytest.approx(1.0)


def test_recording_integration_uses_configured_raw_eog_and_explicit_bipolar_pair():
    fs = 250
    events = (event("p0", EventLabel.PROBE, 1), event("i0", EventLabel.IRRELEVANCE, 2))
    data = np.zeros((3, 1000))
    data[1, events[0].sample_index + 10:events[0].sample_index + 40] = 120e-6
    # A second EOG electrode is the negative member of the configured derivation.
    data[2] = -5e-6
    recording = Recording(
        data,
        fs,
        (
            ChannelInfo("Cz", ChannelRole.BRAIN, "V"),
            ChannelInfo("VEOG_lower", ChannelRole.EYE, "V"),
            ChannelInfo("VEOG_reference", ChannelRole.EYE, "V"),
        ),
        events,
    )
    config = load_config(overrides={
        "blink_correction": {"eog_blink_channel_names": ["VEOG_lower", "VEOG_reference"]}
    })
    result = detect_event_locked_blinks(recording, config=config)
    assert result.event_results[0].status is BlinkStatus.POSITIVE
    assert result.event_results[1].status is BlinkStatus.NEGATIVE
    assert result.for_category(EventLabel.TARGET).eligible_epochs == 0
    np.testing.assert_array_equal(recording.data[1], data[1])


def test_integration_rejects_missing_channels_and_invalid_eog_roles():
    fs = 250
    stimulus = event("p0", EventLabel.PROBE, 1)
    recording = Recording(
        np.zeros((1, 1000)), fs, (ChannelInfo("signal", ChannelRole.EYE, "V"),), (stimulus,)
    )
    with pytest.raises(ValueError, match="Configure blink_correction.eog_blink_channel_names"):
        detect_event_locked_blinks(recording, config=load_config())
    config = load_config(overrides={"blink_correction": {"eog_blink_channel_names": ["missing"]}})
    with pytest.raises(ValueError, match="is missing"):
        detect_event_locked_blinks(recording, config=config)
    config = load_config(overrides={"blink_correction": {"eog_blink_channel_names": ["signal"]}})
    no_events = Recording(np.zeros((1, 1000)), fs, (ChannelInfo("signal", ChannelRole.BRAIN, "V"),), (stimulus,))
    with pytest.raises(ValueError, match="EYE role"):
        detect_event_locked_blinks(no_events, config=config)
    invalid_reference = Recording(
        np.zeros((2, 1000)),
        fs,
        (
            ChannelInfo("VEOG_lower", ChannelRole.EYE, "V"),
            ChannelInfo("FP2", ChannelRole.OTHER, "V"),
        ),
        (stimulus,),
    )
    with pytest.raises(ValueError, match="negative bipolar input must have EYE or BRAIN role"):
        detect_event_locked_blinks(
            invalid_reference,
            config=load_config(overrides={
                "blink_correction": {"eog_blink_channel_names": ["VEOG_lower", "FP2"]}
            }),
        )


def test_erp_core_montage_uses_names_subtraction_order_and_volts(monkeypatch):
    import imprint.analysis.blink as blink_module

    stimulus = event("erp", EventLabel.TARGET, 1)
    data = np.zeros((3, 1000))
    data[0, stimulus.sample_index:stimulus.sample_index + 75] = 100e-6
    data[1, stimulus.sample_index:stimulus.sample_index + 75] = 30e-6
    data[2, stimulus.sample_index:stimulus.sample_index + 75] = 800e-6
    recording = Recording(
        data,
        250,
        (
            ChannelInfo("FP2", ChannelRole.BRAIN, "V"),
            ChannelInfo("VEOG_lower", ChannelRole.EYE, "V"),
            ChannelInfo("HEOG_left", ChannelRole.EYE, "V"),
        ),
        (stimulus,),
        metadata={"signal": {"eog_blink_channel_names": ("VEOG_lower", "FP2")}},
    )
    seen = {}

    def capture(signal, **kwargs):
        seen["signal"] = np.array(signal, copy=True)
        return detect_blink_epoch(signal, **kwargs)

    monkeypatch.setattr(blink_module, "detect_blink_epoch", capture)
    result = detect_event_locked_blinks(recording, config=load_config())

    np.testing.assert_allclose(seen["signal"], -70e-6)
    assert np.max(np.abs(seen["signal"])) < 1e-3  # detector receives volts, not microvolts
    assert result.event_results[0].maximum_peak_to_peak_uv == pytest.approx(0)


def test_blink_montage_uses_recording_volts_when_channel_unit_is_omitted():
    stimulus = event("unit", EventLabel.TARGET, 1)
    recording = Recording(
        np.zeros((2, 1000)),
        250,
        (
            ChannelInfo("VEOG_lower", ChannelRole.EYE),
            ChannelInfo("FP2", ChannelRole.BRAIN, "V"),
        ),
        (stimulus,),
    )
    result = detect_event_locked_blinks(
        recording,
        config=load_config(overrides={
            "blink_correction": {"eog_blink_channel_names": ["VEOG_lower", "FP2"]}
        }),
    )

    assert result.event_results[0].status is BlinkStatus.NEGATIVE


def test_picture_interval_outside_recording_boundary_is_counted_unusable():
    fs = 250
    early_probe = event("early", EventLabel.PROBE, 0.1, fs)
    valid_irrelevance = event("valid", EventLabel.IRRELEVANCE, 1.0, fs)
    recording = Recording(
        np.zeros((1, 320)),
        fs,
        (ChannelInfo("VEOG", ChannelRole.EYE, "V"),),
        (early_probe, valid_irrelevance),
    )
    config = load_config(overrides={
        "blink_correction": {"eog_blink_channel_names": ["VEOG"]}
    })

    result = detect_event_locked_blinks(recording, config=config)

    probe = result.for_category(EventLabel.PROBE)
    irrelevance = result.for_category(EventLabel.IRRELEVANCE)
    assert (probe.blink_positive_epochs, probe.blink_negative_epochs, probe.unusable_epochs) == (0, 1, 0)
    assert probe.eligible_epochs == 1 and probe.blink_proportion == 0.0
    assert (irrelevance.blink_positive_epochs, irrelevance.blink_negative_epochs, irrelevance.unusable_epochs) == (0, 0, 1)
    assert irrelevance.eligible_epochs == 0 and irrelevance.blink_proportion is None
    assert result.probe_minus_irrelevance_difference is None


def test_detection_needs_only_the_picture_interval_not_the_full_analysis_epoch():
    fs = 250
    first = event("at-start", EventLabel.PROBE, 0.0, fs)
    last = event("at-end", EventLabel.IRRELEVANCE, 0.3, fs)
    data = np.zeros((1, 150))
    data[0, 10:35] = 120e-6
    recording = Recording(
        data,
        fs,
        (ChannelInfo("VEOG", ChannelRole.EYE, "V"),),
        (first, last),
    )
    config = load_config(overrides={
        "blink_correction": {"eog_blink_channel_names": ["VEOG"]}
    })

    result = detect_event_locked_blinks(recording, config=config)

    assert result.event_results[0].status is BlinkStatus.POSITIVE
    assert result.event_results[1].status is BlinkStatus.NEGATIVE
    assert result.for_category(EventLabel.PROBE).eligible_epochs == 1
    assert result.for_category(EventLabel.IRRELEVANCE).eligible_epochs == 1
