"""Participant-level recognition checks over derived P300 amplitudes."""

from __future__ import annotations

from numbers import Integral

import numpy as np

from imprint.analysis.bootstrap import bootstrap, evaluate_bootstrap
from imprint.analysis.results import (
    CheckResult,
    CheckStatus,
    RecognitionDecision,
    RecognitionResult,
)
from imprint.config.settings import ImprintConfig


def calculate_recognition_decision(
    probe_amplitudes: list[float],
    irrelevant_amplitudes: list[float],
    irrelevant_dict: dict[str, list[float]],
    target_amplitude: list[float],
    recording_quality: bool,
    *,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> RecognitionResult:
    """ Probe-vs-Irrelevance bootstrap decision."""
    _validate_dependencies(config, rng, seed)

    checks_dict: dict[str, CheckResult] = {}
    probe_count_check = evaluate_probe_count(len(probe_amplitudes), config=config)
    checks_dict["probe_count_check"] = probe_count_check

    recording_quality_check = evaluate_recording_quality(recording_quality)
    checks_dict["recording_quality_check"] = recording_quality_check

    attention_check = evaluate_attention(
        target_amplitude,
        irrelevant_amplitudes,
        config=config,
        rng=rng,
        seed=seed,
    )
    checks_dict["attention_check"] = attention_check

    irrelevant_check = evaluate_irrelevant_vs_irrelevant(
        irrelevant_dict,
        config=config,
        rng=rng,
        seed=seed,
    )
    checks_dict["irrelevance_vs_irrelevance_check"] = irrelevant_check
    investigation_required = irrelevant_check.status is CheckStatus.DETECTED

    if not (
        probe_count_check.passed
        and attention_check.passed
        and recording_quality_check.passed
    ):
        return RecognitionResult(
            result=RecognitionDecision.INCONCLUSIVE,
            checks_dict=checks_dict,
            recognition_rate=None,
            threshold=None,
            total_rounds=None,
            investigation_required=investigation_required,
        )

    bootstrap_result = bootstrap(
        first_amplitudes=probe_amplitudes,
        second_amplitudes=irrelevant_amplitudes,
        first_group_name="probe",
        second_group_name="irrelevant",
        config=config,
        rng=rng,
        seed=int(seed),
    )
    recognition_rate = evaluate_bootstrap(bootstrap_result)
    recognition_threshold = config.bootstrap.recognition_threshold
    recognition_decision = (
        RecognitionDecision.RECOGNISE
        if recognition_rate >= recognition_threshold
        else RecognitionDecision.NOT_RECOGNISE
    )

    return RecognitionResult(
        result=recognition_decision,
        checks_dict=checks_dict,
        recognition_rate=recognition_rate,
        threshold=recognition_threshold,
        total_rounds=len(bootstrap_result.rounds),
        investigation_required=investigation_required,
    )


def evaluate_probe_count(probe_count: int, *, config: ImprintConfig) -> CheckResult:
    minimum_probe_epochs = config.bootstrap.minimum_probe_epochs
    passed = probe_count >= minimum_probe_epochs
    reason = (
        "number of probe epochs is sufficient."
        if passed
        else "number of probe epochs is less than minimum probe epochs threshold."
    )
    return CheckResult(
        passed=passed,
        measured_value=probe_count,
        threshold=minimum_probe_epochs,
        reason=reason,
    )


def evaluate_recording_quality(quality_passed: bool) -> CheckResult:
    return CheckResult(
        passed=quality_passed,
        measured_value=None,
        threshold=None,
        reason=f"recording quality evaluation state:{quality_passed}",
    )


def evaluate_attention(
    target_amplitudes: list[float],
    irrelevance_amplitudes: list[float],
    *,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> CheckResult:
    bootstrap_result = bootstrap(
        target_amplitudes,
        irrelevance_amplitudes,
        first_group_name="target",
        second_group_name="irrelevance",
        config=config,
        rng=rng,
        seed=int(seed),
    )
    attention_rate = evaluate_bootstrap(bootstrap_result)
    attention_threshold = config.attention_evaluation.attention_threshold
    attention_decision = attention_rate >= attention_threshold
    return CheckResult(
        passed=attention_decision,
        measured_value=attention_rate,
        threshold=attention_threshold,
        reason=f"attention probability :{attention_rate}",
    )


def evaluate_irrelevant_vs_irrelevant(
    irrelevance_dict: dict[str, list[float]],
    *,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> CheckResult:
    _validate_dependencies(config, rng, seed)
    deception_checks_threshold = (
        config.additional_deception_checks.deception_checks_threshold
    )

    def insufficient_data(reason: str) -> CheckResult:
        return CheckResult(
            passed=False,
            measured_value=None,
            threshold=deception_checks_threshold,
            reason=reason,
            status=CheckStatus.INSUFFICIENT_DATA,
        )

    if not isinstance(irrelevance_dict, dict) or len(irrelevance_dict) < 2:
        return insufficient_data("At least two irrelevant items with valid measurements are required.")

    validated_groups: dict[str, list[float]] = {}
    for item_id, values in irrelevance_dict.items():
        if not isinstance(item_id, str) or not item_id.strip():
            return insufficient_data("Irrelevant item IDs must be non-empty strings.")
        try:
            amplitudes = np.asarray(values)
        except (TypeError, ValueError, OverflowError):
            return insufficient_data(f"Measurements for {item_id!r} are not a valid numeric sequence.")
        if (
            amplitudes.ndim != 1
            or amplitudes.size == 0
            or not np.issubdtype(amplitudes.dtype, np.number)
            or np.issubdtype(amplitudes.dtype, np.complexfloating)
            or not np.all(np.isfinite(amplitudes))
        ):
            return insufficient_data(
                f"Measurements for {item_id!r} must be a non-empty sequence of finite real numbers."
            )
        try:
            normalized_amplitudes = amplitudes.astype(np.float64)
        except (TypeError, ValueError, OverflowError):
            return insufficient_data(f"Measurements for {item_id!r} cannot be represented as finite amplitudes.")
        if not np.all(np.isfinite(normalized_amplitudes)):
            return insufficient_data(f"Measurements for {item_id!r} cannot be represented as finite amplitudes.")
        validated_groups[item_id] = normalized_amplitudes.tolist()

    for key_1, value_1 in validated_groups.items():
        other_irrelevant_amplitudes = [
            amplitude
            for key_2, value_2 in validated_groups.items()
            if key_2 != key_1
            for amplitude in value_2
        ]
        bootstrap_result = bootstrap(
            value_1,
            other_irrelevant_amplitudes,
            first_group_name=key_1,
            second_group_name=f"other_irrelevant_photos_not_{key_1}",
            config=config,
            rng=rng,
            seed=int(seed),
        )
        rate = evaluate_bootstrap(bootstrap_result)
        if rate >= deception_checks_threshold:
            return CheckResult(
                passed=False,
                measured_value=rate,
                threshold=deception_checks_threshold,
                reason=(
                    f"the {key_1}'s response is higher than all other "
                    "irrelevant photos' responses."
                ),
                status=CheckStatus.DETECTED,
            )

    return CheckResult(
        passed=True,
        measured_value=None,
        threshold=deception_checks_threshold,
        reason="all irrelevant photos responses are similar",
        status=CheckStatus.PASSED,
    )


def _validate_dependencies(
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> None:
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")
    if not isinstance(rng, np.random.Generator):
        raise TypeError("rng must be a numpy.random.Generator")
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed provenance must be a non-negative integer")
