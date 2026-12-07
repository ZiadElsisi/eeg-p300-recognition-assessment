"""TOML loading and validation for the single Imprint default config."""

from __future__ import annotations

import copy
from dataclasses import replace
import json
from pathlib import Path
import sys
import tomllib
from typing import Any, Mapping

from .settings import (
    AdditionalDeceptionChecksSettings,
    AttentionEvaluationSettings,
    ArtifactRejectionSettings,
    BlinkCorrectionSettings,
    BootstrapSettings,
    CountermeasureSettings,
    EpochSettings,
    FilteringSettings,
    ImprintConfig,
    P300Settings,
    ReproducibilitySettings,
    SessionSettings,
    SignalSettings,
    SyntheticSettings,
    SyntheticP300Settings,
)


def default_config_path() -> Path:
    """Return the project-owned configs/default.toml path."""
    project_path = Path(__file__).resolve().parents[3] / "configs" / "default.toml"
    if project_path.is_file():
        return project_path
    return Path(sys.prefix) / "configs" / "default.toml"


def _table(data: object, name: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError(f"Configuration section [{name}] must be a TOML table")
    return data


def _keys(table: dict[str, Any], name: str, allowed: set[str]) -> None:
    unknown = set(table) - allowed
    if unknown:
        values = ", ".join(sorted(unknown))
        raise ValueError(f"Unknown setting(s) in [{name}]: {values}")


def _required(table: dict[str, Any], name: str, key: str) -> Any:
    if key not in table:
        raise ValueError(f"Missing required setting [{name}].{key}")
    return table[key]


def _tuple_strings(value: object, path: str) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{path} must be an array of strings")
    return tuple(value)


def _optional_tuple_strings(value: object, path: str) -> tuple[str, ...] | None:
    if value is None:
        return None
    return _tuple_strings(value, path)


def _merge(base: dict[str, Any], overrides: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in overrides.items():
        if not isinstance(key, str):
            raise ValueError("Configuration override keys must be strings")
        if key in result and isinstance(result[key], dict) and isinstance(value, Mapping):
            result[key] = _merge(result[key], value, f"{prefix}{key}.")
        elif isinstance(value, Mapping):
            result[key] = _merge({}, value, f"{prefix}{key}.")
        else:
            result[key] = copy.deepcopy(value)
    return result


def _build_config(data: object) -> ImprintConfig:
    root = _table(data, "root")
    expected_sections = {
        "signal", "filtering", "epoching", "artifact_rejection", "p300",
        "bootstrap", "blink_correction", "countermeasure", "attention_evaluation",
        "additional_deception_checks", "session",
        "synthetic", "synthetic_p300", "reproducibility", "evaluation", "reporting",
    }
    missing = expected_sections - set(root)
    unknown = set(root) - expected_sections
    if missing:
        raise ValueError(f"Missing required configuration section(s): {', '.join(sorted(missing))}")
    if unknown:
        raise ValueError(f"Unknown configuration section(s): {', '.join(sorted(unknown))}")

    signal_data = _table(root["signal"], "signal")
    _keys(signal_data, "signal", {
        "sampling_rate", "brain_channel_count", "eye_channel_count", "total_channel_count",
        "signal_unit", "brain_channels", "primary_p300_channel", "eye_channels", "eye_device_inputs",
    })
    signal = SignalSettings(
        sampling_rate=_required(signal_data, "signal", "sampling_rate"),
        brain_channel_count=_required(signal_data, "signal", "brain_channel_count"),
        eye_channel_count=_required(signal_data, "signal", "eye_channel_count"),
        total_channel_count=_required(signal_data, "signal", "total_channel_count"),
        signal_unit=_required(signal_data, "signal", "signal_unit"),
        brain_channels=_tuple_strings(_required(signal_data, "signal", "brain_channels"), "signal.brain_channels"),
        primary_p300_channel=_required(signal_data, "signal", "primary_p300_channel"),
        eye_channels=_optional_tuple_strings(signal_data.get("eye_channels"), "signal.eye_channels"),
        eye_device_inputs=_optional_tuple_strings(signal_data.get("eye_device_inputs"), "signal.eye_device_inputs"),
    )

    filtering_data = _table(root["filtering"], "filtering")
    _keys(filtering_data, "filtering", {"filter_type", "low_cutoff_hz", "high_cutoff_hz", "zero_phase", "filter_order"})
    filtering = FilteringSettings(
        filter_type=_required(filtering_data, "filtering", "filter_type"),
        low_cutoff_hz=_required(filtering_data, "filtering", "low_cutoff_hz"),
        high_cutoff_hz=_required(filtering_data, "filtering", "high_cutoff_hz"),
        zero_phase=_required(filtering_data, "filtering", "zero_phase"),
        filter_order=filtering_data.get("filter_order"),
    )

    epoch_data = _table(root["epoching"], "epoching")
    _keys(epoch_data, "epoching", {"epoch_start_seconds", "epoch_end_seconds", "baseline_start_seconds", "baseline_end_seconds"})
    epoching = EpochSettings(
        epoch_start_seconds=_required(epoch_data, "epoching", "epoch_start_seconds"),
        epoch_end_seconds=_required(epoch_data, "epoching", "epoch_end_seconds"),
        baseline_start_seconds=_required(epoch_data, "epoching", "baseline_start_seconds"),
        baseline_end_seconds=_required(epoch_data, "epoching", "baseline_end_seconds"),
    )

    artifact_data = _table(root["artifact_rejection"], "artifact_rejection")
    _keys(artifact_data, "artifact_rejection", {"peak_to_peak_threshold_uv", "apply_to_brain_channels", "inconclusive_on_poor_recording"})
    artifact_rejection = ArtifactRejectionSettings(
        peak_to_peak_threshold_uv=_required(artifact_data, "artifact_rejection", "peak_to_peak_threshold_uv"),
        apply_to_brain_channels=_required(artifact_data, "artifact_rejection", "apply_to_brain_channels"),
        inconclusive_on_poor_recording=_required(artifact_data, "artifact_rejection", "inconclusive_on_poor_recording"),
    )

    p300_data = _table(root["p300"], "p300")
    _keys(p300_data, "p300", {"channel", "measurement_start_ms", "measurement_end_ms", "measurement"})
    p300 = P300Settings(
        channel=_required(p300_data, "p300", "channel"),
        measurement_start_ms=_required(p300_data, "p300", "measurement_start_ms"),
        measurement_end_ms=_required(p300_data, "p300", "measurement_end_ms"),
        measurement=_required(p300_data, "p300", "measurement"),
    )

    bootstrap_data = _table(root["bootstrap"], "bootstrap")
    _keys(bootstrap_data, "bootstrap", {
        "iterations", "recognition_threshold", "minimum_probe_epochs", "comparison_groups",
        "equalize_samples", "resampling_method",
    })
    bootstrap = BootstrapSettings(
        iterations=_required(bootstrap_data, "bootstrap", "iterations"),
        recognition_threshold=_required(bootstrap_data, "bootstrap", "recognition_threshold"),
        minimum_probe_epochs=_required(bootstrap_data, "bootstrap", "minimum_probe_epochs"),
        comparison_groups=_tuple_strings(_required(bootstrap_data, "bootstrap", "comparison_groups"), "bootstrap.comparison_groups"),
        equalize_samples=_required(bootstrap_data, "bootstrap", "equalize_samples"),
        resampling_method=bootstrap_data.get("resampling_method"),
    )

    blink_data = _table(root["blink_correction"], "blink_correction")
    _keys(blink_data, "blink_correction", {
        "method", "use_eye_channels", "compare_probe_irrelevance", "blink_ratio_difference_threshold",
        "require_significant_fisher_test", "remove_category_average_response", "fisher_significance_level",
        "fisher_test_alternative",
        "eog_blink_channel_names", "eog_blink_peak_to_peak_threshold_uv",
        "eog_blink_window_duration_ms", "eog_blink_window_step_ms",
    })
    blink_correction = BlinkCorrectionSettings(
        method=_required(blink_data, "blink_correction", "method"),
        use_eye_channels=_required(blink_data, "blink_correction", "use_eye_channels"),
        compare_probe_irrelevance=_required(blink_data, "blink_correction", "compare_probe_irrelevance"),
        blink_ratio_difference_threshold=_required(blink_data, "blink_correction", "blink_ratio_difference_threshold"),
        require_significant_fisher_test=_required(blink_data, "blink_correction", "require_significant_fisher_test"),
        remove_category_average_response=_required(blink_data, "blink_correction", "remove_category_average_response"),
        fisher_significance_level=blink_data.get("fisher_significance_level"),
        fisher_test_alternative=blink_data.get("fisher_test_alternative"),
        eog_blink_channel_names=_optional_tuple_strings(
            blink_data.get("eog_blink_channel_names"), "blink_correction.eog_blink_channel_names"
        ),
        eog_blink_peak_to_peak_threshold_uv=blink_data.get("eog_blink_peak_to_peak_threshold_uv", 100.0),
        eog_blink_window_duration_ms=blink_data.get("eog_blink_window_duration_ms", 100.0),
        eog_blink_window_step_ms=blink_data.get("eog_blink_window_step_ms", 25.0),
    )

    countermeasure_data = _table(root["countermeasure"], "countermeasure")
    _keys(countermeasure_data, "countermeasure", {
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

    attention_data = _table(root["attention_evaluation"], "attention_evaluation")
    _keys(attention_data, "attention_evaluation", {"attention_threshold"})
    attention_evaluation = AttentionEvaluationSettings(
        attention_threshold=_required(attention_data, "attention_evaluation", "attention_threshold"),
    )

    deception_data = _table(root["additional_deception_checks"], "additional_deception_checks")
    _keys(deception_data, "additional_deception_checks", {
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

    session_data = _table(root["session"], "session")
    _keys(session_data, "session", {
        "probe_pictures", "picture_set_count", "probe_pictures_per_set", "irrelevance_pictures_per_set",
        "target_pictures_per_set", "repetitions_per_picture", "block_count", "picture_duration_ms",
        "inter_picture_interval_min_seconds", "inter_picture_interval_max_seconds",
        "approximate_stimulus_duration_minutes", "initial_delay_seconds",
        "legacy_fixed_inter_event_interval_seconds", "total_trials",
    })
    session = SessionSettings(
        probe_pictures=_tuple_strings(_required(session_data, "session", "probe_pictures"), "session.probe_pictures"),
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

    synthetic_data = _table(root["synthetic"], "synthetic")
    _keys(synthetic_data, "synthetic", {
        "duration_s", "brain_noise_uv", "alpha_uv", "alpha_band_hz", "line_noise_uv",
        "line_freq_hz", "drift_uv", "drift_band_hz", "alpha_envelope_frequency_range_hz",
        "alpha_channel_gain_range", "alpha_envelope_modulation", "line_channel_gain_range",
        "drift_component_count", "drift_component_weight_range",
    })

    reproducibility_data = _table(root["reproducibility"], "reproducibility")
    _keys(reproducibility_data, "reproducibility", {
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
        n_channels=signal.total_channel_count,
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

    synthetic_p300_data = _table(root["synthetic_p300"], "synthetic_p300")
    _keys(synthetic_p300_data, "synthetic_p300", {
        "peak_latency_ms", "width_ms", "recognized_amplitude_uv", "baseline_amplitude_uv",
        "target_amplitude_uv", "selected_irrelevance_amplitude_uv", "selected_irrelevance_count",
        "reduced_attention_amplitude_scale", "trial_amplitude_sd_uv", "trial_latency_sd_ms", "channel_gains",
    })
    channel_gains_data = _table(_required(synthetic_p300_data, "synthetic_p300", "channel_gains"), "synthetic_p300.channel_gains")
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

    evaluation_data = _table(root["evaluation"], "evaluation")
    _keys(evaluation_data, "evaluation", {"keep_proxy_labels_explicit"})
    reporting_data = _table(root["reporting"], "reporting")
    _keys(reporting_data, "reporting", {"output_directory", "format"})

    return ImprintConfig(
        signal=signal,
        filtering=filtering,
        epoching=epoching,
        artifact_rejection=artifact_rejection,
        p300=p300,
        bootstrap=bootstrap,
        blink_correction=blink_correction,
        countermeasure=countermeasure,
        attention_evaluation=attention_evaluation,
        additional_deception_checks=additional_deception_checks,
        session=session,
        synthetic=synthetic,
        synthetic_p300=synthetic_p300,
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
    default_path = default_config_path()
    config_path = Path(path) if path is not None else default_path
    if not config_path.is_absolute() and not config_path.is_file():
        if config_path.parts and config_path.parts[0] == "configs":
            config_path = default_path.parent / config_path.name
        else:
            config_path = default_path.parent / config_path
    if not config_path.is_file():
        raise FileNotFoundError(f"Imprint configuration file not found: {config_path}")
    try:
        with config_path.open("rb") as stream:
            data = tomllib.load(stream)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in {config_path}: {exc}") from exc
    if overrides is not None:
        if not isinstance(overrides, Mapping):
            raise ValueError("overrides must be a mapping of configuration sections")
        data = _merge(data, overrides)
    config = _build_config(data)
    if overrides:
        try:
            override_json = json.dumps(overrides, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise ValueError("Configuration overrides must contain TOML-compatible values") from exc
        config = replace(config, overrides_json=override_json)
    return config
