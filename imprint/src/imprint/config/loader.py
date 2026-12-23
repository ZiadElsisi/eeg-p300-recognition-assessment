"""
This file reads  [default.Toml] and extracts all its sections and values.
It then checks that every expected section and value is present, with nothing missing or unknown.
Next, it creates a settings object for each section.
 Finally, it wraps all of them in a single ImprintConfig object and returns it to the rest of the system

"""

from __future__ import annotations
import copy
from dataclasses import replace
import json
from pathlib import Path
import tomllib
from typing import Any, Mapping

from .settings import (
    AdditionalDeceptionChecksSettings,
    AttentionEvaluationSettings,
    ArtifactRejectionSettings,
    BlinkCheckSettings,
    BootstrapSettings,
    CountermeasureSettings,
    EogRegressionSettings,
    EpochSettings,
    FilteringSettings,
    ImprintConfig,
    P300Settings,
    ReproducibilitySettings,
    SessionSettings,
    SignalSettings,
    SyntheticEyeSettings,
    SyntheticSettings,
    SyntheticP300Settings,
)


def default_config_path() -> Path:
    """Returns the default toml path; load_config reports it if the file is missing"""

    return Path(__file__).resolve().parents[3] / "configs" / "default.toml"


def _is_dict(data, name: str) :
    """Checks if the given object is dictionary"""
    if not isinstance(data, dict):
        raise ValueError(f"Configuration section [{name}] must be a TOML table (dictionary)")
    return data


def _reject_unknown_keys(dict: dict, name: str, allowed : set[str])  :
    """Check is the dict keys is allowed"""
    unknown = set(dict) - allowed
    if unknown:
        values = ", ".join(sorted(unknown))
        raise ValueError(f"Unknown setting(s) in [{name}]: {values}")


def _required(dict: dict[str, Any], name: str, key: str) -> Any:
    """check if certain dict keys exist as it's required"""
    if key not in dict:
        raise ValueError(f"Missing required setting [{name}].{key}")
    return dict[key]


def _as_tuple(values):
    """TOML arrays load as lists; an optional setting that is missing stays None"""
    return None if values is None else tuple(values)


def _merge(settings: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of settings with the changes applied."""
    result = copy.deepcopy(settings)
    for name, new_value in changes.items():
        old_value = result.get(name)
        if isinstance(old_value, dict) and isinstance(new_value, dict): ## If we are modifying part of dictionary we call the same function again
            result[name] = _merge(old_value, new_value)  # a section: change only what's inside it
        else:
            result[name] = new_value                     # a single value: replace it
    return result


def _build_config(data: object) -> ImprintConfig:
    root = _is_dict(data, "root")
    expected_sections = {
        "signal", "filtering", "epoching", "artifact_rejection", "p300",
        "bootstrap", "blink_check", "eog_regression", "countermeasure", "attention_evaluation",
        "additional_deception_checks", "session",
        "synthetic", "synthetic_p300", "synthetic_eye", "reproducibility", "evaluation", "reporting",
    }
    missing = expected_sections - set(root)
    unknown = set(root) - expected_sections
    if missing:
        raise ValueError(f"Missing required configuration section(s): {', '.join(sorted(missing))}")
    if unknown:
        raise ValueError(f"Unknown configuration section(s): {', '.join(sorted(unknown))}")

    signal_data = _is_dict(root["signal"], "signal")
    _reject_unknown_keys(signal_data, "signal", {
        "sampling_rate", "brain_channel_count", "eye_channel_count",
        "signal_unit", "brain_channels", "primary_p300_channel", "eye_channels", "eye_device_inputs",
    })
    signal = SignalSettings(
        sampling_rate=_required(signal_data, "signal", "sampling_rate"),
        brain_channel_count=_required(signal_data, "signal", "brain_channel_count"),
        eye_channel_count=_required(signal_data, "signal", "eye_channel_count"),
        signal_unit=_required(signal_data, "signal", "signal_unit"),
        brain_channels=_as_tuple(_required(signal_data, "signal", "brain_channels")),
        primary_p300_channel=_required(signal_data, "signal", "primary_p300_channel"),
        eye_channels=_as_tuple(signal_data.get("eye_channels")),
        eye_device_inputs=_as_tuple(signal_data.get("eye_device_inputs")),
    )

    filtering_data = _is_dict(root["filtering"], "filtering")
    _reject_unknown_keys(filtering_data, "filtering", {"filter_type", "low_cutoff_hz", "high_cutoff_hz", "zero_phase", "filter_order"})
    filtering = FilteringSettings(
        filter_type=_required(filtering_data, "filtering", "filter_type"),
        low_cutoff_hz=_required(filtering_data, "filtering", "low_cutoff_hz"),
        high_cutoff_hz=_required(filtering_data, "filtering", "high_cutoff_hz"),
        zero_phase=_required(filtering_data, "filtering", "zero_phase"),
        filter_order=filtering_data.get("filter_order"),
    )

    epoch_data = _is_dict(root["epoching"], "epoching")
    _reject_unknown_keys(epoch_data, "epoching", {"epoch_start_seconds", "epoch_end_seconds", "baseline_start_seconds", "baseline_end_seconds"})
    epoching = EpochSettings(
        epoch_start_seconds=_required(epoch_data, "epoching", "epoch_start_seconds"),
        epoch_end_seconds=_required(epoch_data, "epoching", "epoch_end_seconds"),
        baseline_start_seconds=_required(epoch_data, "epoching", "baseline_start_seconds"),
        baseline_end_seconds=_required(epoch_data, "epoching", "baseline_end_seconds"),
    )

    artifact_data = _is_dict(root["artifact_rejection"], "artifact_rejection")
    _reject_unknown_keys(artifact_data, "artifact_rejection", {"peak_to_peak_threshold_uv", "apply_to_brain_channels", "inconclusive_on_poor_recording"})
    artifact_rejection = ArtifactRejectionSettings(
        peak_to_peak_threshold_uv=_required(artifact_data, "artifact_rejection", "peak_to_peak_threshold_uv"),
        apply_to_brain_channels=_required(artifact_data, "artifact_rejection", "apply_to_brain_channels"),
        inconclusive_on_poor_recording=_required(artifact_data, "artifact_rejection", "inconclusive_on_poor_recording"),
    )

    p300_data = _is_dict(root["p300"], "p300")
    _reject_unknown_keys(p300_data, "p300", {"channel", "measurement_start_ms", "measurement_end_ms", "measurement"})
    p300 = P300Settings(
        channel=_required(p300_data, "p300", "channel"),
        measurement_start_ms=_required(p300_data, "p300", "measurement_start_ms"),
        measurement_end_ms=_required(p300_data, "p300", "measurement_end_ms"),
        measurement=_required(p300_data, "p300", "measurement"),
    )

    bootstrap_data = _is_dict(root["bootstrap"], "bootstrap")
    _reject_unknown_keys(bootstrap_data, "bootstrap", {
        "iterations", "recognition_threshold", "minimum_probe_epochs", "comparison_groups",
        "equalize_samples", "resampling_method",
    })
    bootstrap = BootstrapSettings(
        iterations=_required(bootstrap_data, "bootstrap", "iterations"),
        recognition_threshold=_required(bootstrap_data, "bootstrap", "recognition_threshold"),
        minimum_probe_epochs=_required(bootstrap_data, "bootstrap", "minimum_probe_epochs"),
        comparison_groups=_as_tuple(_required(bootstrap_data, "bootstrap", "comparison_groups")),
        equalize_samples=_required(bootstrap_data, "bootstrap", "equalize_samples"),
        resampling_method=bootstrap_data.get("resampling_method"),
    )

    blink_data = _is_dict(root["blink_check"], "blink_check")
    _reject_unknown_keys(blink_data, "blink_check", {
        "channels", "blink_threshold_uv", "time_after_picture_ms", "window_ms", "window_step_ms", "minimum_trials",
        "share_difference_threshold", "significance_level",
    })
    blink_check = BlinkCheckSettings(
        channels=_as_tuple(_required(blink_data, "blink_check", "channels")),
        blink_threshold_uv=_required(blink_data, "blink_check", "blink_threshold_uv"),
        time_after_picture_ms=_required(blink_data, "blink_check", "time_after_picture_ms"),
        window_ms=_required(blink_data, "blink_check", "window_ms"),
        window_step_ms=_required(blink_data, "blink_check", "window_step_ms"),
        minimum_trials=_required(blink_data, "blink_check", "minimum_trials"),
        share_difference_threshold=_required(blink_data, "blink_check", "share_difference_threshold"),
        significance_level=_required(blink_data, "blink_check", "significance_level"),
    )

    countermeasure_data = _is_dict(root["countermeasure"], "countermeasure")
    _reject_unknown_keys(countermeasure_data, "countermeasure", {
        "irrelevance_comparison_threshold", "reaction_time_difference_threshold_ms",
        "reaction_time_difference_minimum_valid_trials",
        "compare_against_remaining_irrelevance", "deception_flag_on_detection",
    })
    countermeasure = CountermeasureSettings(
        irrelevance_comparison_threshold=_required(countermeasure_data, "countermeasure", "irrelevance_comparison_threshold"),
        reaction_time_difference_threshold_ms=_required(countermeasure_data, "countermeasure", "reaction_time_difference_threshold_ms"),
        reaction_time_difference_minimum_valid_trials=_required(
            countermeasure_data,
            "countermeasure",
            "reaction_time_difference_minimum_valid_trials",
        ),
        compare_against_remaining_irrelevance=_required(countermeasure_data, "countermeasure", "compare_against_remaining_irrelevance"),
        deception_flag_on_detection=_required(countermeasure_data, "countermeasure", "deception_flag_on_detection"),
    )

    attention_data = _is_dict(root["attention_evaluation"], "attention_evaluation")
    _reject_unknown_keys(attention_data, "attention_evaluation", {"attention_threshold"})
    attention_evaluation = AttentionEvaluationSettings(
        attention_threshold=_required(attention_data, "attention_evaluation", "attention_threshold"),
    )

    deception_data = _is_dict(root["additional_deception_checks"], "additional_deception_checks")
    _reject_unknown_keys(deception_data, "additional_deception_checks", {
        "deception_checks_threshold", "reaction_time_anomaly_modified_z_cutoff",
        "reaction_time_anomaly_minimum_valid_trials", "reaction_time_anomaly_response_policy",
    })
    additional_deception_checks = AdditionalDeceptionChecksSettings(
        deception_checks_threshold=_required(deception_data, "additional_deception_checks", "deception_checks_threshold"),
        reaction_time_anomaly_modified_z_cutoff=_required(
            deception_data,
            "additional_deception_checks",
            "reaction_time_anomaly_modified_z_cutoff",
        ),
        reaction_time_anomaly_minimum_valid_trials=_required(
            deception_data,
            "additional_deception_checks",
            "reaction_time_anomaly_minimum_valid_trials",
        ),
        reaction_time_anomaly_response_policy=_required(
            deception_data,
            "additional_deception_checks",
            "reaction_time_anomaly_response_policy",
        ),
    )

    session_data = _is_dict(root["session"], "session")
    _reject_unknown_keys(session_data, "session", {
        "probe_pictures", "picture_set_count", "probe_pictures_per_set", "irrelevance_pictures_per_set",
        "target_pictures_per_set", "repetitions_per_picture", "block_count", "picture_duration_ms",
        "inter_picture_interval_min_seconds", "inter_picture_interval_max_seconds",
        "approximate_stimulus_duration_minutes", "initial_delay_seconds",
        "legacy_fixed_inter_event_interval_seconds", "total_trials",
    })
    session = SessionSettings(
        probe_pictures=_as_tuple(_required(session_data, "session", "probe_pictures")),
        picture_set_count=_required(session_data, "session", "picture_set_count"),
        probe_pictures_per_set=_required(session_data, "session", "probe_pictures_per_set"),
        irrelevance_pictures_per_set=_required(session_data, "session", "irrelevance_pictures_per_set"),
        target_pictures_per_set=_required(session_data, "session", "target_pictures_per_set"),
        repetitions_per_picture=_required(session_data, "session", "repetitions_per_picture"),
        block_count=_required(session_data, "session", "block_count"),
        picture_duration_ms=_required(session_data, "session", "picture_duration_ms"),
        inter_picture_interval_min_seconds=_required(session_data, "session", "inter_picture_interval_min_seconds"),
        inter_picture_interval_max_seconds=_required(session_data, "session", "inter_picture_interval_max_seconds"),
        approximate_stimulus_duration_minutes=_required(session_data, "session", "approximate_stimulus_duration_minutes"),
        initial_delay_seconds=session_data.get("initial_delay_seconds", 1.0),
        legacy_fixed_inter_event_interval_seconds=session_data.get("legacy_fixed_inter_event_interval_seconds", 1.0),
    )
    declared_total = session_data.get("total_trials")
    if declared_total is not None and declared_total != session.total_trials:
        raise ValueError(
            f"session.total_trials is {declared_total}, but picture counts derive {session.total_trials}"
        )

    synthetic_data = _is_dict(root["synthetic"], "synthetic")
    _reject_unknown_keys(synthetic_data, "synthetic", {
        "duration_s", "brain_noise_uv", "alpha_uv", "alpha_band_hz", "line_noise_uv",
        "line_freq_hz", "drift_uv", "drift_band_hz", "alpha_envelope_frequency_range_hz",
        "alpha_channel_gain_range", "alpha_envelope_modulation", "line_channel_gain_range",
        "drift_component_count", "drift_component_weight_range",
    })

    reproducibility_data = _is_dict(root["reproducibility"], "reproducibility")
    _reject_unknown_keys(reproducibility_data, "reproducibility", {
        "default_seed", "capture_effective_config", "capture_overrides", "capture_code_revision",
        "capture_software_versions", "capture_source_identity",
    })
    reproducibility = ReproducibilitySettings(
        default_seed=_required(reproducibility_data, "reproducibility", "default_seed"),
        capture_effective_config=_required(reproducibility_data, "reproducibility", "capture_effective_config"),
        capture_overrides=_required(reproducibility_data, "reproducibility", "capture_overrides"),
        capture_code_revision=_required(reproducibility_data, "reproducibility", "capture_code_revision"),
        capture_software_versions=_required(reproducibility_data, "reproducibility", "capture_software_versions"),
        capture_source_identity=_required(reproducibility_data, "reproducibility", "capture_source_identity"),
    )
    synthetic = SyntheticSettings(
        n_channels=signal.brain_channel_count + signal.eye_channel_count,
        sampling_rate=signal.sampling_rate,
        duration_s=_required(synthetic_data, "synthetic", "duration_s"),
        seed=reproducibility.default_seed,
        brain_noise_uv=_required(synthetic_data, "synthetic", "brain_noise_uv"),
        alpha_uv=_required(synthetic_data, "synthetic", "alpha_uv"),
        alpha_band_hz=tuple(_required(synthetic_data, "synthetic", "alpha_band_hz")),
        line_noise_uv=_required(synthetic_data, "synthetic", "line_noise_uv"),
        line_freq_hz=_required(synthetic_data, "synthetic", "line_freq_hz"),
        drift_uv=_required(synthetic_data, "synthetic", "drift_uv"),
        drift_band_hz=tuple(_required(synthetic_data, "synthetic", "drift_band_hz")),
        alpha_envelope_frequency_range_hz=tuple(_required(synthetic_data, "synthetic", "alpha_envelope_frequency_range_hz")),
        alpha_channel_gain_range=tuple(_required(synthetic_data, "synthetic", "alpha_channel_gain_range")),
        alpha_envelope_modulation=_required(synthetic_data, "synthetic", "alpha_envelope_modulation"),
        line_channel_gain_range=tuple(_required(synthetic_data, "synthetic", "line_channel_gain_range")),
        drift_component_count=_required(synthetic_data, "synthetic", "drift_component_count"),
        drift_component_weight_range=tuple(_required(synthetic_data, "synthetic", "drift_component_weight_range")),
    )

    synthetic_p300_data = _is_dict(root["synthetic_p300"], "synthetic_p300")
    _reject_unknown_keys(synthetic_p300_data, "synthetic_p300", {
        "peak_latency_ms", "width_ms", "recognized_amplitude_uv", "baseline_amplitude_uv",
        "target_amplitude_uv", "selected_irrelevance_amplitude_uv", "selected_irrelevance_count",
        "reduced_attention_amplitude_scale", "trial_amplitude_sd_uv", "trial_latency_sd_ms", "channel_gains",
    })
    channel_gains_data = _is_dict(_required(synthetic_p300_data, "synthetic_p300", "channel_gains"), "synthetic_p300.channel_gains")
    synthetic_p300 = SyntheticP300Settings(
        peak_latency_ms=_required(synthetic_p300_data, "synthetic_p300", "peak_latency_ms"),
        width_ms=_required(synthetic_p300_data, "synthetic_p300", "width_ms"),
        recognized_amplitude_uv=_required(synthetic_p300_data, "synthetic_p300", "recognized_amplitude_uv"),
        baseline_amplitude_uv=_required(synthetic_p300_data, "synthetic_p300", "baseline_amplitude_uv"),
        target_amplitude_uv=_required(synthetic_p300_data, "synthetic_p300", "target_amplitude_uv"),
        selected_irrelevance_amplitude_uv=_required(synthetic_p300_data, "synthetic_p300", "selected_irrelevance_amplitude_uv"),
        selected_irrelevance_count=_required(synthetic_p300_data, "synthetic_p300", "selected_irrelevance_count"),
        reduced_attention_amplitude_scale=_required(synthetic_p300_data, "synthetic_p300", "reduced_attention_amplitude_scale"),
        trial_amplitude_sd_uv=_required(synthetic_p300_data, "synthetic_p300", "trial_amplitude_sd_uv"),
        trial_latency_sd_ms=_required(synthetic_p300_data, "synthetic_p300", "trial_latency_sd_ms"),
        channel_gains=tuple((name, gain) for name, gain in channel_gains_data.items()),
    )

    eye_data = _is_dict(root["synthetic_eye"], "synthetic_eye")
    _reject_unknown_keys(eye_data, "synthetic_eye", {
        "blinks_per_minute", "blink_rate_spread", "blink_size_uv", "blink_size_sd_uv",
        "blink_duration_range_ms", "blink_delay_ms", "blink_delay_sd_ms", "blink_shares",
        "deliberate_blink_chance", "deliberate_blink_delay_range_ms",
        "eye_movement_max_uv", "eye_movement_interval_s", "eye_movement_shares",
        "calibration_duration_s", "calibration_blink_interval_s",
        "calibration_look_interval_s", "calibration_look_uv",
    })
    blink_shares_data = _is_dict(_required(eye_data, "synthetic_eye", "blink_shares"), "synthetic_eye.blink_shares")
    movement_shares_data = _is_dict(
        _required(eye_data, "synthetic_eye", "eye_movement_shares"), "synthetic_eye.eye_movement_shares"
    )
    synthetic_eye = SyntheticEyeSettings(
        blinks_per_minute=_required(eye_data, "synthetic_eye", "blinks_per_minute"),
        blink_rate_spread=_required(eye_data, "synthetic_eye", "blink_rate_spread"),
        blink_size_uv=_required(eye_data, "synthetic_eye", "blink_size_uv"),
        blink_size_sd_uv=_required(eye_data, "synthetic_eye", "blink_size_sd_uv"),
        blink_duration_range_ms=_as_tuple(_required(eye_data, "synthetic_eye", "blink_duration_range_ms")),
        blink_delay_ms=_required(eye_data, "synthetic_eye", "blink_delay_ms"),
        blink_delay_sd_ms=_required(eye_data, "synthetic_eye", "blink_delay_sd_ms"),
        blink_shares=tuple(blink_shares_data.items()),
        deliberate_blink_chance=_required(eye_data, "synthetic_eye", "deliberate_blink_chance"),
        deliberate_blink_delay_range_ms=_as_tuple(_required(eye_data, "synthetic_eye", "deliberate_blink_delay_range_ms")),
        eye_movement_max_uv=_required(eye_data, "synthetic_eye", "eye_movement_max_uv"),
        eye_movement_interval_s=_required(eye_data, "synthetic_eye", "eye_movement_interval_s"),
        eye_movement_shares=tuple(movement_shares_data.items()),
        calibration_duration_s=_required(eye_data, "synthetic_eye", "calibration_duration_s"),
        calibration_blink_interval_s=_required(eye_data, "synthetic_eye", "calibration_blink_interval_s"),
        calibration_look_interval_s=_required(eye_data, "synthetic_eye", "calibration_look_interval_s"),
        calibration_look_uv=_required(eye_data, "synthetic_eye", "calibration_look_uv"),
    )

    regression_data = _is_dict(root["eog_regression"], "eog_regression")
    _reject_unknown_keys(regression_data, "eog_regression", {"learn_low_hz", "learn_high_hz"})
    eog_regression = EogRegressionSettings(
        learn_low_hz=_required(regression_data, "eog_regression", "learn_low_hz"),
        learn_high_hz=_required(regression_data, "eog_regression", "learn_high_hz"),
    )

    evaluation_data = _is_dict(root["evaluation"], "evaluation")
    _reject_unknown_keys(evaluation_data, "evaluation", {"keep_proxy_labels_explicit"})
    reporting_data = _is_dict(root["reporting"], "reporting")
    _reject_unknown_keys(reporting_data, "reporting", {"output_directory", "format"})

    return ImprintConfig(
        signal=signal,
        filtering=filtering,
        epoching=epoching,
        artifact_rejection=artifact_rejection,
        p300=p300,
        bootstrap=bootstrap,
        blink_check=blink_check,
        eog_regression=eog_regression,
        countermeasure=countermeasure,
        attention_evaluation=attention_evaluation,
        additional_deception_checks=additional_deception_checks,
        session=session,
        synthetic=synthetic,
        synthetic_p300=synthetic_p300,
        synthetic_eye=synthetic_eye,
        reproducibility=reproducibility,
        keep_proxy_labels_explicit=_required(evaluation_data, "evaluation", "keep_proxy_labels_explicit"),
        reporting_output_directory=_required(reporting_data, "reporting", "output_directory"),
        reporting_format=_required(reporting_data, "reporting", "format"),
    )


def load_config(
    path: str | Path | None = None,
    *,
    overrides: Mapping[str, Any] | None = None,
) -> ImprintConfig:
    """Load TOML configuration, apply optional nested overrides, and validate it."""
    default_path = default_config_path() ## Get the Toml Path
    config_path = Path(path) if path is not None else default_path ## If you want to pass different Toml File as parameter

    if not config_path.is_file():
        config_path = default_path.parent / config_path  # Check if it's inside the configs folder
    if not config_path.is_file():
        raise FileNotFoundError(f"Imprint configuration file not found: {config_path}")

    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8")) ## Convert the TMOL into an object
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in {config_path}: {exc}") from exc

    data = _merge(data, overrides or {})
    config = _build_config(data)
    return replace(config, overrides_json=json.dumps(overrides or {}, sort_keys=True))
