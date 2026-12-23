import json

import pytest

from imprint.config import BlinkCheckSettings, EogRegressionSettings, SyntheticEyeSettings, default_config_path, load_config
from imprint.data.synthetic import generate_recording_data


def test_default_toml_loads_all_sections_and_approved_values():
    config = load_config()

    assert default_config_path().name == "default.toml"
    assert config.signal.brain_channel_count == 6
    assert config.signal.eye_channel_count == 2
    assert config.signal.eye_channels is None
    assert config.signal.signal_unit == "V"
    assert config.filtering.low_cutoff_hz == pytest.approx(0.1)
    assert config.filtering.high_cutoff_hz == pytest.approx(30.0)
    assert config.epoching.epoch_start_seconds == pytest.approx(-0.2)
    assert config.epoching.epoch_end_seconds == pytest.approx(1.5)
    assert config.epoching.baseline_start_seconds == pytest.approx(-0.2)
    assert config.epoching.baseline_end_seconds == pytest.approx(0.0)
    assert config.artifact_rejection.peak_to_peak_threshold_uv == pytest.approx(150.0)
    assert config.p300.channel == "Pz"
    assert config.p300.measurement_start_ms == pytest.approx(300.0)
    assert config.p300.measurement_end_ms == pytest.approx(600.0)
    assert config.synthetic_p300.peak_latency_ms == pytest.approx(400.0)
    assert dict(config.synthetic_p300.channel_gains)["Pz"] == pytest.approx(1.0)
    assert config.bootstrap.comparison_groups == ("Probe", "Irrelevance")
    assert config.bootstrap.iterations == 1000
    assert config.bootstrap.minimum_probe_epochs == 10
    assert config.bootstrap.recognition_threshold == pytest.approx(0.90)
    assert config.blink_check == BlinkCheckSettings(
        channels=("EYE_VERTICAL",),
        blink_threshold_uv=100.0,
        time_after_picture_ms=1000.0,
        window_ms=100.0,
        window_step_ms=25.0,
        minimum_trials=10,
        share_difference_threshold=0.10,
        significance_level=0.05,
    )
    assert config.eog_regression == EogRegressionSettings(learn_low_hz=0.5, learn_high_hz=6.0)
    assert config.synthetic_eye == SyntheticEyeSettings(
        blinks_per_minute=12.0,
        blink_rate_spread=0.4,
        blink_size_uv=200.0,
        blink_size_sd_uv=40.0,
        blink_duration_range_ms=(200.0, 400.0),
        blink_delay_ms=600.0,
        blink_delay_sd_ms=200.0,
        blink_shares=(("Fz", 0.19), ("Cz", 0.10), ("Pz", 0.05), ("P3", 0.05), ("P4", 0.05), ("Oz", 0.02)),
        deliberate_blink_chance=0.60,
        deliberate_blink_delay_range_ms=(300.0, 600.0),
        eye_movement_max_uv=30.0,
        eye_movement_interval_s=3.0,
        eye_movement_shares=(("Fz", 0.05), ("Cz", 0.03), ("Pz", 0.01), ("P3", -0.02), ("P4", 0.02), ("Oz", 0.0)),
        calibration_duration_s=60.0,
        calibration_blink_interval_s=2.0,
        calibration_look_interval_s=1.0,
        calibration_look_uv=180.0,
    )
    assert config.attention_evaluation.attention_threshold == pytest.approx(0.8)
    assert config.additional_deception_checks.deception_checks_threshold == pytest.approx(0.99)
    assert config.additional_deception_checks.reaction_time_anomaly_modified_z_cutoff == pytest.approx(3.5)
    assert config.additional_deception_checks.reaction_time_anomaly_minimum_valid_trials == 3
    assert config.additional_deception_checks.reaction_time_anomaly_response_policy == "include_all"
    assert config.countermeasure.reaction_time_difference_threshold_ms == pytest.approx(50.0)
    assert config.countermeasure.reaction_time_difference_minimum_valid_trials == 3


def test_session_totals_are_derived_and_consistent():
    config = load_config()

    assert config.session.picture_count == 12
    assert config.session.total_trials == 480
    assert config.session.trials_per_block == 120
    assert config.session.block_count == 4


def test_undecided_values_remain_unset():
    config = load_config()

    assert config.signal.eye_channels is None
    assert config.signal.eye_device_inputs is None
    assert config.filtering.filter_order is None
    assert config.bootstrap.resampling_method == "with_replacement"


def test_nested_overrides_change_effective_settings_and_generator_behavior():
    config = load_config(overrides={"synthetic": {"duration_s": 2.0}})

    assert config.synthetic.duration_s == 2.0
    assert generate_recording_data(config).shape == (8, 500)


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"signal": {"sampling_rate": 0}}, "sampling_rate must be positive"),
        ({"signal": {"brain_channels": ["Fz", "Fz", "Pz", "P3", "P4", "Oz"]}}, "each configured brain channel exactly once"),
        ({"signal": {"eye_channels": ["Fz", "VEOG"]}}, "must not overlap"),
        ({"epoching": {"epoch_start_seconds": 2.0}}, "must be earlier"),
        ({"epoching": {"baseline_start_seconds": -0.3}}, "must lie within"),
        ({"filtering": {"high_cutoff_hz": 125.0}}, "below the Nyquist"),
        ({"bootstrap": {"iterations": 0}}, "bootstrap.iterations must be a positive integer"),
        ({"bootstrap": {"recognition_threshold": 1.1}}, "between 0 and 1"),
        ({"attention_evaluation": {"attention_threshold": 1.1}}, "attention_threshold must be between 0 and 1"),
        ({"additional_deception_checks": {"deception_checks_threshold": -0.1}}, "deception_checks_threshold must be between 0 and 1"),
        ({"additional_deception_checks": {"reaction_time_anomaly_modified_z_cutoff": 0.0}}, "reaction_time_anomaly_modified_z_cutoff must be positive"),
        ({"additional_deception_checks": {"reaction_time_anomaly_minimum_valid_trials": 0}}, "reaction_time_anomaly_minimum_valid_trials must be a positive integer"),
        ({"countermeasure": {"reaction_time_difference_minimum_valid_trials": 0}}, "reaction_time_difference_minimum_valid_trials must be a positive integer"),
        ({"blink_check": {"channels": []}}, "one or two different channel names"),
        ({"blink_check": {"channels": ["VEOG", "VEOG"]}}, "one or two different channel names"),
        ({"blink_check": {"blink_threshold_uv": 0}}, "blink_threshold_uv must be positive"),
        ({"blink_check": {"window_step_ms": 101}}, "window_step_ms must not exceed"),
        ({"eog_regression": {"learn_low_hz": 6}}, "learn_low_hz < learn_high_hz"),
        ({"synthetic_eye": {"calibration_duration_s": 0}}, "calibration_duration_s must be positive"),
        ({"blink_check": {"window_ms": 1001}}, "window_ms must not exceed blink_check.time_after_picture_ms"),
        ({"blink_check": {"time_after_picture_ms": 0}}, "time_after_picture_ms must be positive"),
        ({"blink_check": {"time_after_picture_ms": 2001}}, "must not exceed session.inter_picture_interval_min_seconds"),
        ({"blink_check": {"minimum_trials": 0}}, "minimum_trials must be a positive integer"),
        ({"blink_check": {"share_difference_threshold": 1.1}}, "share_difference_threshold must be between 0 and 1"),
        ({"blink_check": {"significance_level": 0}}, "significance_level must be above 0 and below 1"),
        ({"session": {"inter_picture_interval_min_seconds": 4.0}}, "no greater than its maximum"),
        ({"session": {"block_count": 7}}, "must divide evenly into block_count"),
    ],
)
def test_invalid_overrides_are_rejected(overrides, message):
    with pytest.raises(ValueError, match=message):
        load_config(overrides=overrides)


def test_unknown_configuration_settings_are_rejected():
    with pytest.raises(ValueError, match="Unknown setting.*signal"):
        load_config(overrides={"signal": {"mystery": 1}})


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"synthetic_p300": {"peak_latency_ms": 0}}, "peak_latency_ms must be positive"),
        ({"synthetic_p300": {"width_ms": -1}}, "width_ms must be positive"),
        ({"synthetic_p300": {"recognized_amplitude_uv": -1}}, "recognized_amplitude_uv must be non-negative"),
        ({"synthetic_p300": {"reduced_attention_amplitude_scale": 1.1}}, "must be between 0 and 1"),
        ({"synthetic_p300": {"trial_latency_sd_ms": -1}}, "trial_latency_sd_ms must be non-negative"),
        ({"synthetic_p300": {"channel_gains": {"Pz": 0}}}, "primary P300 channel gain must be positive"),
    ],
)
def test_invalid_synthetic_p300_settings_are_rejected(overrides, message):
    with pytest.raises(ValueError, match=message):
        load_config(overrides=overrides)


@pytest.mark.parametrize(
    "setting, value, message",
    [
        ("blinks_per_minute", -1, "blinks_per_minute must be non-negative"),
        ("blink_rate_spread", -0.1, "blink_rate_spread must be non-negative"),
        ("blink_size_uv", -1, "blink_size_uv must be non-negative"),
        ("blink_size_sd_uv", -1, "blink_size_sd_uv must be non-negative"),
        ("blink_duration_range_ms", [0, 400], "blink_duration_range_ms must be"),
        ("blink_duration_range_ms", [400, 200], "blink_duration_range_ms must be"),
        ("blink_duration_range_ms", [200], "blink_duration_range_ms must be"),
        ("blink_delay_ms", -1, "blink_delay_ms must be non-negative"),
        ("blink_delay_sd_ms", -1, "blink_delay_sd_ms must be non-negative"),
        ("blink_shares", {"Pz": -0.1}, "blink_shares.Pz must be between 0 and 1"),
        ("blink_shares", {"Pz": 1.1}, "blink_shares.Pz must be between 0 and 1"),
        ("blink_shares", {"F7": 0.1}, "blink_shares must define each configured brain channel exactly once"),
        ("deliberate_blink_chance", 1.1, "deliberate_blink_chance must be between 0 and 1"),
        ("deliberate_blink_delay_range_ms", [600, 300], "deliberate_blink_delay_range_ms must be"),
        ("deliberate_blink_delay_range_ms", [-1, 300], "deliberate_blink_delay_range_ms must be"),
        ("eye_movement_max_uv", -1, "eye_movement_max_uv must be non-negative"),
        ("eye_movement_interval_s", 0, "eye_movement_interval_s must be positive"),
        ("eye_movement_shares", {"P3": -1.1}, "eye_movement_shares.P3 must be between -1 and 1"),
        ("eye_movement_shares", {"F7": 0.1}, "eye_movement_shares must define each configured brain channel exactly once"),
        ("mystery", 1, r"Unknown setting.*synthetic_eye"),
    ],
)
def test_invalid_synthetic_eye_settings_are_rejected(setting, value, message):
    with pytest.raises(ValueError, match=message):
        load_config(overrides={"synthetic_eye": {setting: value}})


def test_blinks_and_eye_movements_can_be_switched_off():
    config = load_config(overrides={"synthetic_eye": {"blinks_per_minute": 0, "eye_movement_max_uv": 0}})

    assert config.synthetic_eye.blinks_per_minute == 0
    assert config.synthetic_eye.eye_movement_max_uv == 0


def test_effective_config_serializes_synthetic_eye_settings():
    effective = load_config().to_dict()["synthetic_eye"]

    assert effective["blinks_per_minute"] == pytest.approx(12.0)
    assert effective["blink_shares"]["Pz"] == pytest.approx(0.05)
    assert effective["eye_movement_shares"]["P3"] == pytest.approx(-0.02)


def test_effective_config_serializes_synthetic_p300_settings():
    config = load_config()
    effective = config.to_dict()
    assert effective["synthetic_p300"]["peak_latency_ms"] == pytest.approx(400.0)
    assert effective["synthetic_p300"]["channel_gains"]["Pz"] == pytest.approx(1.0)


def test_effective_config_can_be_serialized(tmp_path):
    config = load_config(overrides={"synthetic": {"duration_s": 3.0}})
    path = config.save_effective_config(tmp_path / "runs" / "effective.json")
    data = json.loads(path.read_text(encoding="utf-8"))

    assert data["synthetic"]["duration_s"] == 3.0
    assert data["session"]["total_trials"] == 480
    assert data["session"]["trials_per_block"] == 120
    assert data["overrides"] == {"synthetic": {"duration_s": 3.0}}


def test_override_capture_can_be_disabled():
    config = load_config(overrides={"synthetic": {"duration_s": 2.0}, "reproducibility": {"capture_overrides": False}})

    assert config.synthetic.duration_s == 2.0
    assert config.to_dict()["overrides"] == {}
