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
    blink_check: CheckResult,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
    inconclusive_required: bool = False,
    require_complete_groups: bool = False,
) -> RecognitionResult:
    """
    Determines whether the participant recognizes the Probe stimuli by comparing
    their P300 amplitudes with those of the Irrelevance stimuli using bootstrap analysis.

    The blink check comes first. If the participant blinks suspiciously often on Probe
    pictures, the result is INCONCLUSIVE. If the blinks could not be checked, there is
    no decision (None). In both cases, the other checks are not run.

    Before making the recognition decision, evaluates three conditions:
        1. Probe count: Ensures that enough Probe measurements are available.
        2. Recording quality: Ensures that the EEG recording meets quality requirements.
        3. Attention: Checks whether the participant demonstrates sufficient attention
           using their Target responses.

    If any of these checks fail, the result is INCONCLUSIVE and no recognition
    decision is made.

    If all three checks pass, bootstrap analysis compares the Probe and Irrelevance
    amplitudes. The participant is classified as RECOGNISE or NOT_RECOGNISE
    based on whether the bootstrap recognition rate reaches the configured threshold.

    Separately, compares Irrelevance stimuli against one another to detect unusually
    high responses to particular stimuli. If this check fails, an investigation is
    required, regardless of the main recognition result.

    All check results and the final decision are returned in a RecognitionResult.
    """
    _validate_dependencies(config, rng, seed)

    # Check recording quality after artifact rejection
    quality_passed = recording_quality and not inconclusive_required

    # Check for missing P300 data before running bootstrap
    missing_data = []

    if require_complete_groups or inconclusive_required:

        if not probe_amplitudes:
            missing_data.append("No valid probe amplitudes.")

        if not target_amplitude:
            missing_data.append("No valid target amplitudes.")

        if not irrelevant_amplitudes:
            missing_data.append("No valid irrelevant amplitudes.")

        if len(irrelevant_dict) < 2:
            missing_data.append(
                "Fewer than two irrelevant stimulus groups."
            )

    # Stop recognition if data is insufficient or all epochs are rejected
    if inconclusive_required or missing_data:

        checks = {
            "blink_check": blink_check,
            "recording_quality_check": CheckResult(
                passed=quality_passed,
                measured_value=None,
                threshold=None,
                reason=(
                    "All epochs rejected."
                    if inconclusive_required
                    else f"Recording quality: {quality_passed}"
                ),
            ),
        }

        if missing_data:
            checks["p300_data_check"] = CheckResult(
                passed=False,
                measured_value=None,
                threshold=None,
                reason=" ".join(missing_data),
            )

        # Preserve the existing blink decision policy
        blinks_unchecked = blink_check.status is CheckStatus.INSUFFICIENT_DATA

        return RecognitionResult(
            result=(
                None
                if blinks_unchecked and not inconclusive_required
                else RecognitionDecision.INCONCLUSIVE
            ),
            checks_dict=checks,
            investigation_required=False,
            recognition_rate=None,
            total_rounds=None,
            threshold=None,
        )

    checks_dict: dict[str, CheckResult] = {"blink_check": blink_check}
    if not blink_check.passed:
        detected = blink_check.status is CheckStatus.DETECTED
        return RecognitionResult(
            result=RecognitionDecision.INCONCLUSIVE if detected else None,
            checks_dict=checks_dict,
            recognition_rate=None,
            threshold=None,
            total_rounds=None,
            investigation_required=False,
        )

    probe_count_check = evaluate_probe_count(len(probe_amplitudes), config=config)
    checks_dict["probe_count_check"] = probe_count_check

    recording_quality_check = evaluate_recording_quality(quality_passed)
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
    # A NumPy bool here would make the participant report unserializable.
    attention_decision = bool(attention_rate >= attention_threshold)
    return CheckResult(
        passed=attention_decision,
        measured_value=attention_rate,
        threshold=attention_threshold,
        reason=f"attention probability :{attention_rate}",
    )


def insufficient(threshold: float, reason: str) -> CheckResult:
    """Return the result of a check that did not have enough data to run."""
    return CheckResult(
        passed=False,
        measured_value=None,
        threshold=threshold,
        reason=reason,
        status=CheckStatus.INSUFFICIENT_DATA,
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

    if not isinstance(irrelevance_dict, dict):
        return insufficient(deception_checks_threshold, "Irrelevance measurements must be provided by stimulus item.")
    if len(irrelevance_dict) < 2:
        return insufficient(deception_checks_threshold, "At least two Irrelevance items are required.")

    # Validate every item before the first bootstrap, so a malformed later item
    # cannot follow partial processing of earlier ones.
    for stimulus_id, amplitudes in irrelevance_dict.items():
        if not isinstance(stimulus_id, str) or not stimulus_id.strip():
            return insufficient(deception_checks_threshold, "Irrelevance item IDs must be non-empty strings.")
        try:
            values = np.asarray(amplitudes)
        except (TypeError, ValueError):
            return insufficient(deception_checks_threshold, f"Irrelevance item {stimulus_id!r} has invalid measurements.")
        if values.ndim != 1 or values.size == 0:
            return insufficient(
                deception_checks_threshold,
                f"Irrelevance item {stimulus_id!r} must contain a non-empty "
                "one-dimensional measurement group."
            )
        if not np.issubdtype(values.dtype, np.number) or np.issubdtype(
            values.dtype, np.complexfloating
        ):
            return insufficient(
                deception_checks_threshold,
                f"Irrelevance item {stimulus_id!r} measurements must be real numeric values."
            )
        if not np.all(np.isfinite(values)):
            return insufficient(
                deception_checks_threshold,
                f"Irrelevance item {stimulus_id!r} measurements must all be finite."
            )

    for key_1, value_1 in irrelevance_dict.items():
        other_irrelevant_amplitudes = [
            amplitude
            for key_2, value_2 in irrelevance_dict.items()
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
