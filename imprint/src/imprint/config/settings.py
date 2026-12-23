"""
This file describes what a valid setting looks like.
 It defines one settings class for each section of the file, such as the filter,
  the epochs, the bootstrap and the session. Each class lists the values it needs and the rules they must follow
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Any

from ..core.value_validation import finite_real, fraction, positive_int


@dataclass(frozen=True) ## frozen : Locks it so data fields can't be modified
class SignalSettings:
    sampling_rate: float
    brain_channel_count: int
    eye_channel_count: int
    signal_unit: str
    brain_channels: tuple[str, ...]
    primary_p300_channel: str
    eye_channels: tuple[str, ...] = None
    eye_device_inputs: tuple[str, ...] = None

    def __post_init__(self) :
        if finite_real("signal.sampling_rate", self.sampling_rate) <= 0:
            raise ValueError("signal.sampling_rate must be positive")
        positive_int("signal.brain_channel_count", self.brain_channel_count)
        positive_int("signal.eye_channel_count", self.eye_channel_count)

        if self.brain_channel_count != len(self.brain_channels):
            raise ValueError("signal.brain_channel_count must match signal.brain_channels")
        if self.signal_unit != "V":
            raise ValueError("signal.signal_unit must be canonical volts ('V')")
        if self.primary_p300_channel not in self.brain_channels:
            raise ValueError("signal.primary_p300_channel must be one of the brain channels")

        if self.eye_channels and len(self.eye_channels) != self.eye_channel_count:
            raise ValueError("signal.eye_channels must match signal.eye_channel_count")

        if self.eye_device_inputs and  len(self.eye_device_inputs) != self.eye_channel_count:

            raise ValueError("signal.eye_device_inputs must match signal.eye_channel_count")

        if self.eye_channels and set(self.brain_channels).intersection(self.eye_channels):
            raise ValueError("signal.brain_channels and signal.eye_channels must not overlap")


@dataclass(frozen=True)
class FilteringSettings:
    filter_type: str
    low_cutoff_hz: float
    high_cutoff_hz: float
    zero_phase: bool
    filter_order: int  = None

    def validate(self, sampling_rate: float) :
        low = finite_real("filtering.low_cutoff_hz", self.low_cutoff_hz)
        high = finite_real("filtering.high_cutoff_hz", self.high_cutoff_hz)


        if low <= 0 or low >= high:
            raise ValueError("filtering cutoffs must satisfy 0 < low_cutoff_hz < high_cutoff_hz")
        if high >= sampling_rate / 2:
            raise ValueError("filtering.high_cutoff_hz must be below the Nyquist frequency")
        if not isinstance(self.zero_phase, bool):
            raise ValueError("filtering.zero_phase must be a boolean")
        if self.filter_order is not None:
            positive_int("filtering.filter_order", self.filter_order)


@dataclass(frozen=True)
class EpochSettings:
    epoch_start_seconds: float
    epoch_end_seconds: float
    baseline_start_seconds: float
    baseline_end_seconds: float

    def __post_init__(self) :
        start = finite_real("epoching.epoch_start_seconds", self.epoch_start_seconds)
        end = finite_real("epoching.epoch_end_seconds", self.epoch_end_seconds)
        baseline_start = finite_real("epoching.baseline_start_seconds", self.baseline_start_seconds)
        baseline_end = finite_real("epoching.baseline_end_seconds", self.baseline_end_seconds)

        if start >= end:
            raise ValueError("epoching.epoch_start_seconds must be earlier than epoch_end_seconds")
        if baseline_start >= baseline_end:
            raise ValueError("epoching.baseline_start_seconds must be earlier than baseline_end_seconds")
        if baseline_start < start or baseline_end > end:
            raise ValueError("epoching baseline interval must lie within the epoch interval")


@dataclass(frozen=True)
class ArtifactRejectionSettings:
    peak_to_peak_threshold_uv: float
    apply_to_brain_channels: bool
    inconclusive_on_poor_recording: bool

    def __post_init__(self) :
        if finite_real("artifact_rejection.peak_to_peak_threshold_uv", self.peak_to_peak_threshold_uv) <= 0:
            raise ValueError("artifact_rejection.peak_to_peak_threshold_uv must be positive")
        if not isinstance(self.apply_to_brain_channels, bool):
            raise ValueError("artifact_rejection.apply_to_brain_channels must be a boolean")
        if not isinstance(self.inconclusive_on_poor_recording, bool):
            raise ValueError("artifact_rejection.inconclusive_on_poor_recording must be a boolean")


@dataclass(frozen=True)
class P300Settings:
    channel: str
    measurement_start_ms: float
    measurement_end_ms: float
    measurement: str

    def __post_init__(self) :
        start = finite_real("p300.measurement_start_ms", self.measurement_start_ms)
        end = finite_real("p300.measurement_end_ms", self.measurement_end_ms)

        if not isinstance(self.channel, str) or not self.channel.strip():
            raise ValueError("p300.channel must be a non-empty channel name")
        if start < 0:
            raise ValueError("p300.measurement_start_ms must be non-negative")
        if start >= end:
            raise ValueError("p300 measurement start must be earlier than its end")
        if self.measurement != "mean_amplitude":
            raise ValueError("p300.measurement must be 'mean_amplitude'")


@dataclass(frozen=True)
class SyntheticP300Settings:
    """Provisional event-related waveform and channel distribution settings."""

    peak_latency_ms: float
    width_ms: float
    recognized_amplitude_uv: float
    baseline_amplitude_uv: float
    target_amplitude_uv: float
    selected_irrelevance_amplitude_uv: float
    selected_irrelevance_count: int
    reduced_attention_amplitude_scale: float
    trial_amplitude_sd_uv: float
    trial_latency_sd_ms: float
    channel_gains: tuple[tuple[str, float], ...]

    def __post_init__(self) :
        if finite_real("synthetic_p300.peak_latency_ms", self.peak_latency_ms) <= 0:
            raise ValueError("synthetic_p300.peak_latency_ms must be positive")
        if finite_real("synthetic_p300.width_ms", self.width_ms) <= 0:
            raise ValueError("synthetic_p300.width_ms must be positive")

        for name in ("recognized_amplitude_uv", "baseline_amplitude_uv", "target_amplitude_uv","selected_irrelevance_amplitude_uv", "trial_amplitude_sd_uv",):
            if finite_real(f"synthetic_p300.{name}", getattr(self, name)) < 0:
                raise ValueError(f"synthetic_p300.{name} must be non-negative")



        fraction("synthetic_p300.reduced_attention_amplitude_scale", self.reduced_attention_amplitude_scale)

        if finite_real("synthetic_p300.trial_latency_sd_ms", self.trial_latency_sd_ms) < 0:
            raise ValueError("synthetic_p300.trial_latency_sd_ms must be non-negative")
        if not self.channel_gains:
            raise ValueError("synthetic_p300.channel_gains must not be empty")
        for name, gain in self.channel_gains:
            if finite_real(f"synthetic_p300.channel_gains.{name}", gain) < 0:
                raise ValueError(f"synthetic_p300.channel_gains.{name} must be non-negative")


@dataclass(frozen=True)
class SyntheticEyeSettings:
    """Provisional settings for simulated blinks and sideways eye movements."""

    blinks_per_minute: float
    blink_rate_spread: float
    blink_size_uv: float
    blink_size_sd_uv: float
    blink_duration_range_ms: tuple[float, float]
    blink_delay_ms: float
    blink_delay_sd_ms: float
    blink_shares: tuple[tuple[str, float], ...]
    deliberate_blink_chance: float
    deliberate_blink_delay_range_ms: tuple[float, float]
    eye_movement_max_uv: float
    eye_movement_interval_s: float
    eye_movement_shares: tuple[tuple[str, float], ...]
    calibration_duration_s: float
    calibration_blink_interval_s: float
    calibration_look_interval_s: float
    calibration_look_uv: float

    def __post_init__(self) -> None:
        for name in (
            "blinks_per_minute", "blink_rate_spread", "blink_size_uv", "blink_size_sd_uv",
            "blink_delay_ms", "blink_delay_sd_ms", "eye_movement_max_uv",
        ):
            if finite_real(f"synthetic_eye.{name}", getattr(self, name)) < 0:
                raise ValueError(f"synthetic_eye.{name} must be non-negative")
        for name in (
            "eye_movement_interval_s", "calibration_duration_s", "calibration_blink_interval_s",
            "calibration_look_interval_s", "calibration_look_uv",
        ):
            if finite_real(f"synthetic_eye.{name}", getattr(self, name)) <= 0:
                raise ValueError(f"synthetic_eye.{name} must be positive")

        durations = [finite_real("synthetic_eye.blink_duration_range_ms", value) for value in self.blink_duration_range_ms]
        if len(durations) != 2 or not 0 < durations[0] <= durations[1]:
            raise ValueError("synthetic_eye.blink_duration_range_ms must be a positive minimum and a maximum")

        fraction("synthetic_eye.deliberate_blink_chance", self.deliberate_blink_chance)
        delays = [
            finite_real("synthetic_eye.deliberate_blink_delay_range_ms", value)
            for value in self.deliberate_blink_delay_range_ms
        ]
        if len(delays) != 2 or not 0 <= delays[0] <= delays[1]:
            raise ValueError("synthetic_eye.deliberate_blink_delay_range_ms must be a non-negative minimum and a maximum")

        for channel, share in self.blink_shares:
            fraction(f"synthetic_eye.blink_shares.{channel}", share)
        for channel, share in self.eye_movement_shares:
            if abs(finite_real(f"synthetic_eye.eye_movement_shares.{channel}", share)) > 1:
                raise ValueError(f"synthetic_eye.eye_movement_shares.{channel} must be between -1 and 1")


@dataclass(frozen=True)
class BootstrapSettings:
    iterations: int
    recognition_threshold: float
    minimum_probe_epochs: int
    comparison_groups: tuple[str, ...]
    equalize_samples: bool
    resampling_method: str  = None

    def __post_init__(self) :
        positive_int("bootstrap.iterations", self.iterations)
        positive_int("bootstrap.minimum_probe_epochs", self.minimum_probe_epochs)
        fraction("bootstrap.recognition_threshold", self.recognition_threshold)

        if self.resampling_method is not None:
            if not isinstance(self.resampling_method, str) or not self.resampling_method.strip():
                raise ValueError("bootstrap.resampling_method must be a non-empty string when specified")
            if self.resampling_method not in {"without_replacement", "with_replacement"}:
                raise ValueError(
                    "bootstrap.resampling_method must be 'without_replacement' or 'with_replacement'"
                )


@dataclass(frozen=True)
class BlinkCheckSettings:
    """How blinks are found, and when more blinks on Probe pictures are suspicious."""

    channels: tuple[str, ...]
    blink_threshold_uv: float
    time_after_picture_ms: float
    window_ms: float
    window_step_ms: float
    minimum_trials: int
    share_difference_threshold: float
    significance_level: float

    def __post_init__(self) -> None:
        if (
            not isinstance(self.channels, tuple)
            or len(self.channels) not in (1, 2)
            or any(not isinstance(name, str) or not name.strip() for name in self.channels)
            or len(set(self.channels)) != len(self.channels)
        ):
            raise ValueError("blink_check.channels must be one or two different channel names")
        for name in ("blink_threshold_uv", "time_after_picture_ms", "window_ms", "window_step_ms"):
            if finite_real(f"blink_check.{name}", getattr(self, name)) <= 0:
                raise ValueError(f"blink_check.{name} must be positive")
        if self.window_step_ms > self.window_ms:
            raise ValueError("blink_check.window_step_ms must not exceed blink_check.window_ms")
        if self.window_ms > self.time_after_picture_ms:
            raise ValueError("blink_check.window_ms must not exceed blink_check.time_after_picture_ms")
        positive_int("blink_check.minimum_trials", self.minimum_trials)
        fraction("blink_check.share_difference_threshold", self.share_difference_threshold)
        if not 0 < finite_real("blink_check.significance_level", self.significance_level) < 1:
            raise ValueError("blink_check.significance_level must be above 0 and below 1")


@dataclass(frozen=True)
class EogRegressionSettings:
    """The part of the calibration from which the eye signal amounts are learned."""

    learn_low_hz: float
    learn_high_hz: float

    def __post_init__(self) -> None:
        low = finite_real("eog_regression.learn_low_hz", self.learn_low_hz)
        high = finite_real("eog_regression.learn_high_hz", self.learn_high_hz)
        if not 0 < low < high:
            raise ValueError("eog_regression must satisfy 0 < learn_low_hz < learn_high_hz")


@dataclass(frozen=True)
class CountermeasureSettings:
    irrelevance_comparison_threshold: float
    reaction_time_difference_threshold_ms: float
    reaction_time_difference_minimum_valid_trials: int
    compare_against_remaining_irrelevance: bool
    deception_flag_on_detection: bool

    def __post_init__(self) :

        fraction("countermeasure.irrelevance_comparison_threshold", self.irrelevance_comparison_threshold)
        if finite_real("countermeasure.reaction_time_difference_threshold_ms", self.reaction_time_difference_threshold_ms) <= 0:
            raise ValueError("countermeasure.reaction_time_difference_threshold_ms must be positive")

        positive_int("countermeasure.reaction_time_difference_minimum_valid_trials",self.reaction_time_difference_minimum_valid_trials)
        for name in ("compare_against_remaining_irrelevance", "deception_flag_on_detection"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"countermeasure.{name} must be a boolean")


@dataclass(frozen=True)
class AttentionEvaluationSettings:
    """Threshold for the later target-attention analysis stage."""

    attention_threshold: float

    def __post_init__(self) -> None:
        fraction("attention_evaluation.attention_threshold", self.attention_threshold)


@dataclass(frozen=True)
class AdditionalDeceptionChecksSettings:
    """Settings for independently reported secondary deception checks."""

    deception_checks_threshold: float
    reaction_time_anomaly_modified_z_cutoff: float
    reaction_time_anomaly_minimum_valid_trials: int
    reaction_time_anomaly_response_policy: str

    def __post_init__(self):
        fraction("additional_deception_checks.deception_checks_threshold", self.deception_checks_threshold)

        cutoff = finite_real("additional_deception_checks.reaction_time_anomaly_modified_z_cutoff",self.reaction_time_anomaly_modified_z_cutoff)
        if cutoff <= 0:
            raise ValueError(
                "additional_deception_checks.reaction_time_anomaly_modified_z_cutoff must be positive"
            )
        positive_int("additional_deception_checks.reaction_time_anomaly_minimum_valid_trials",self.reaction_time_anomaly_minimum_valid_trials,)


@dataclass(frozen=True)
class SessionSettings:
    probe_pictures: tuple[str, ...]
    picture_set_count: int
    probe_pictures_per_set: int
    irrelevance_pictures_per_set: int
    target_pictures_per_set: int
    repetitions_per_picture: int
    block_count: int
    picture_duration_ms: float
    inter_picture_interval_min_seconds: float
    inter_picture_interval_max_seconds: float
    approximate_stimulus_duration_minutes: float
    initial_delay_seconds: float = 1.0
    legacy_fixed_inter_event_interval_seconds: float = 1.0

    def __post_init__(self) :
        for field_name in (
            "picture_set_count", "probe_pictures_per_set", "irrelevance_pictures_per_set",
            "target_pictures_per_set", "repetitions_per_picture", "block_count",
        ):
            positive_int(f"session.{field_name}", getattr(self, field_name))

        if self.probe_pictures_per_set * self.picture_set_count != len(self.probe_pictures):
            raise ValueError("session.probe_pictures must match probe_pictures_per_set × picture_set_count")

        if finite_real("session.picture_duration_ms", self.picture_duration_ms) <= 0:
            raise ValueError("session.picture_duration_ms must be positive")

        low = finite_real("session.inter_picture_interval_min_seconds", self.inter_picture_interval_min_seconds)
        high = finite_real("session.inter_picture_interval_max_seconds", self.inter_picture_interval_max_seconds)

        if low <= 0 or low > high:
            raise ValueError("session interval minimum must be positive and no greater than its maximum")
        if finite_real("session.approximate_stimulus_duration_minutes", self.approximate_stimulus_duration_minutes) <= 0:
            raise ValueError("session.approximate_stimulus_duration_minutes must be positive")
        if finite_real("session.initial_delay_seconds", self.initial_delay_seconds) < 0:
            raise ValueError("session.initial_delay_seconds must be non-negative")
        if finite_real("session.legacy_fixed_inter_event_interval_seconds", self.legacy_fixed_inter_event_interval_seconds) <= 0:
            raise ValueError("session.legacy_fixed_inter_event_interval_seconds must be positive")
        if self.total_trials % self.block_count != 0:
            raise ValueError("session.total_trials must divide evenly into block_count")


    @property
    def picture_count(self) -> int:
        return self.picture_set_count * (
            self.probe_pictures_per_set
            + self.irrelevance_pictures_per_set
            + self.target_pictures_per_set
        )

    @property
    def total_trials(self) -> int:
        return self.picture_count * self.repetitions_per_picture

    @property
    def trials_per_block(self) -> int:
        return self.total_trials // self.block_count




@dataclass(frozen=True)
class SyntheticSettings:

    n_channels: int
    sampling_rate: float
    duration_s: float
    seed: int
    brain_noise_uv: float
    alpha_uv: float
    alpha_band_hz: tuple[float, float]
    line_noise_uv: float
    line_freq_hz: float
    drift_uv: float
    drift_band_hz: tuple[float, float]
    alpha_envelope_frequency_range_hz: tuple[float, float]
    alpha_channel_gain_range: tuple[float, float]
    alpha_envelope_modulation: float
    line_channel_gain_range: tuple[float, float]
    drift_component_count: int
    drift_component_weight_range: tuple[float, float]

    @property
    def n_samples(self) -> int:
        return int(self.sampling_rate * self.duration_s)

    @property
    def duration_realized_s(self) -> float:
        return self.n_samples / self.sampling_rate

    def validate(self) -> None:
        positive_int("synthetic.n_channels", self.n_channels)
        if finite_real("synthetic.sampling_rate", self.sampling_rate) <= 0:
            raise ValueError("synthetic.sampling_rate must be positive")

        if finite_real("synthetic.duration_s", self.duration_s) <= 0 or self.n_samples < 1:
            raise ValueError("synthetic.duration_s must produce at least one sample")

        for name in ("brain_noise_uv", "alpha_uv", "line_noise_uv", "drift_uv"):
            if finite_real(f"synthetic.{name}", getattr(self, name)) < 0:
                raise ValueError(f"synthetic.{name} must be non-negative")

        for name, band in (
            ("alpha_band_hz", self.alpha_band_hz),
            ("drift_band_hz", self.drift_band_hz),
            ("alpha_envelope_frequency_range_hz", self.alpha_envelope_frequency_range_hz),
            ("alpha_channel_gain_range", self.alpha_channel_gain_range),
            ("line_channel_gain_range", self.line_channel_gain_range),
            ("drift_component_weight_range", self.drift_component_weight_range),
        ):

            if len(band) != 2 or not all(math.isfinite(float(value)) for value in band):
                raise ValueError(f"synthetic.{name} must contain two finite frequencies")
            if band[0] < 0 or band[0] >= band[1]:
                raise ValueError(f"synthetic.{name} must satisfy 0 <= low < high")
            if name in ("alpha_band_hz", "drift_band_hz", "alpha_envelope_frequency_range_hz") and band[1] >= self.sampling_rate / 2:
                raise ValueError(f"synthetic.{name} must be below Nyquist")

        fraction("synthetic.alpha_envelope_modulation", self.alpha_envelope_modulation)
        positive_int("synthetic.drift_component_count", self.drift_component_count)
        line_frequency = finite_real("synthetic.line_frequency_hz", self.line_freq_hz)
        if self.line_noise_uv > 0 and not 0 < line_frequency < self.sampling_rate / 2:
            raise ValueError("synthetic.line_frequency_hz must be below Nyquist when line noise is enabled")


@dataclass(frozen=True)
class ReproducibilitySettings:
    default_seed: int
    capture_effective_config: bool
    capture_overrides: bool
    capture_code_revision: bool
    capture_software_versions: bool
    capture_source_identity: bool

    def __post_init__(self) -> None:
        for name in (
            "capture_effective_config", "capture_overrides", "capture_code_revision",
            "capture_software_versions", "capture_source_identity",
        ):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"reproducibility.{name} must be a boolean")


@dataclass(frozen=True)
class ImprintConfig:
    signal: SignalSettings
    filtering: FilteringSettings
    epoching: EpochSettings
    artifact_rejection: ArtifactRejectionSettings
    p300: P300Settings
    bootstrap: BootstrapSettings
    blink_check: BlinkCheckSettings
    eog_regression: EogRegressionSettings
    countermeasure: CountermeasureSettings
    attention_evaluation: AttentionEvaluationSettings
    additional_deception_checks: AdditionalDeceptionChecksSettings
    session: SessionSettings
    synthetic: SyntheticSettings
    synthetic_p300: SyntheticP300Settings
    synthetic_eye: SyntheticEyeSettings
    reproducibility: ReproducibilitySettings
    keep_proxy_labels_explicit: bool
    reporting_output_directory: str
    reporting_format: str
    overrides_json: str = "{}"

    def __post_init__(self) -> None:
        self.filtering.validate(self.signal.sampling_rate)
        if self.p300.channel != self.signal.primary_p300_channel:
            raise ValueError("p300.channel must match signal.primary_p300_channel")

        ## Otherwise a blink after the next picture would be counted for this one
        if self.blink_check.time_after_picture_ms > self.session.inter_picture_interval_min_seconds * 1000:
            raise ValueError("blink_check.time_after_picture_ms must not exceed session.inter_picture_interval_min_seconds")
        if self.synthetic.sampling_rate != self.signal.sampling_rate:
            raise ValueError("synthetic sampling rate must match signal.sampling_rate")
        if self.synthetic.seed != self.reproducibility.default_seed:
            raise ValueError("synthetic seed must come from reproducibility.default_seed")
        gains = dict(self.synthetic_p300.channel_gains)
        if set(gains) != set(self.signal.brain_channels):
            raise ValueError("synthetic_p300.channel_gains must define each configured brain channel exactly once")
        if gains.get(self.signal.primary_p300_channel, 0.0) <= 0:
            raise ValueError("synthetic_p300 primary P300 channel gain must be positive")
        for name in ("blink_shares", "eye_movement_shares"):
            if set(dict(getattr(self.synthetic_eye, name))) != set(self.signal.brain_channels):
                raise ValueError(f"synthetic_eye.{name} must define each configured brain channel exactly once")
        if not isinstance(self.keep_proxy_labels_explicit, bool):
            raise ValueError("evaluation.keep_proxy_labels_explicit must be a boolean")
        if not self.reporting_output_directory.strip():
            raise ValueError("reporting.output_directory must be non-empty")
        if not self.reporting_format.strip():
            raise ValueError("reporting.format must be non-empty")
        self.synthetic.validate()

    def to_dict(self) -> dict[str, Any]:
        """Return the effective configuration, including values derived at load time."""
        result = asdict(self)
        result["synthetic_p300"]["channel_gains"] = dict(self.synthetic_p300.channel_gains)
        for name in ("blink_shares", "eye_movement_shares"):
            result["synthetic_eye"][name] = dict(getattr(self.synthetic_eye, name))
        result["session"].update(
            picture_count=self.session.picture_count,
            total_trials=self.session.total_trials,
            trials_per_block=self.session.trials_per_block,
        )
        # Keep the same sections as the TOML file.
        result["evaluation"] = {"keep_proxy_labels_explicit": result.pop("keep_proxy_labels_explicit")}
        result["reporting"] = {
            "output_directory": result.pop("reporting_output_directory"),
            "format": result.pop("reporting_format"),
        }
        result["overrides"] = json.loads(self.overrides_json) if self.reproducibility.capture_overrides else {}
        del result["overrides_json"]
        return result

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True)

    def save_effective_config(self, path: str | Path) -> Path:
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(self.to_json() + "\n", encoding="utf-8")
        return output_path
