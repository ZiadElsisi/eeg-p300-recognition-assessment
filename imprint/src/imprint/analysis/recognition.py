"""Participant-level recognition checks over derived P300 amplitudes."""

from __future__ import annotations

from numbers import Integral

import numpy as np

from imprint.analysis.bootstrap import bootstrap, evaluate_bootstrap
from imprint.analysis.blink import BlinkRatioResult
from imprint.analysis.blink_countermeasure import (
    BlinkCountermeasureStatus,
    evaluate_blink_countermeasure,
)
from imprint.analysis.results import (
    CheckResult,
    CheckStatus,
    RecognitionDecision,
    RecognitionResult,
)
from imprint.analysis.reaction_time import (
    InitialReactionTimeDifferenceResult,
    ReactionTimeAnomalyResult,
    ReactionTimeExtraction,
    evaluate_initial_reaction_time_difference as evaluate_initial_rt_difference,
    evaluate_reaction_time_anomalies,
)
from imprint.config.settings import ImprintConfig


def _validate_dependencies(
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> None:
    """Check the injected dependencies required by the bootstrap API."""
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")
    if not isinstance(rng, np.random.Generator):
        raise TypeError("rng must be a numpy.random.Generator")
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed provenance must be a non-negative integer")


def calculate_recognition_decision(
    probe_amplitudes: list,
    irrelevant_amplitudes: list,
    irrelevant_dict: dict[str, list],
    target_amplitude: list,
    recording_quality: bool,
    *,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
    blink_ratio_result: BlinkRatioResult,
    reaction_time_extraction: ReactionTimeExtraction | None = None,
    participant_id: str | None = None,
) -> RecognitionResult:
    """Apply the existing checks and Probe-vs-Irrelevance decision rule.

    Configuration and the planned random stream are caller supplied. Seed is
    carried to bootstrap results as provenance and does not initialize RNG.
    The required Task 23 result is checked by Task 24 before the P300
    statistic: a triggered check returns INCONCLUSIVE, while unresolved or
    insufficient Task 24 inputs return no recognition decision.

    When RT events are supplied, ``participant_id`` must identify the same
    participant as the P300 arrays. The arrays themselves carry no participant
    identity, so this explicit caller assertion is required before RT checks run.
    """
    _validate_dependencies(config, rng, seed)
    if reaction_time_extraction is not None and not isinstance(
        reaction_time_extraction, ReactionTimeExtraction
    ):
        raise TypeError("reaction_time_extraction must be a ReactionTimeExtraction or None")
    if participant_id is not None and (
        not isinstance(participant_id, str) or not participant_id.strip()
    ):
        raise ValueError("participant_id must be a non-empty string or None")
    checks_dict = {}
    reaction_time_anomaly_result = None
    initial_rt_difference_result = evaluate_initial_rt_difference(
        reaction_time_extraction,
        config=config,
        participant_id=participant_id,
        require_participant_identity=reaction_time_extraction is not None,
    )
    checks_dict["initial_reaction_time_difference_check"] = initial_rt_difference_result.check
    if reaction_time_extraction is not None:
        event_participant_ids = {event.participant_id for event in reaction_time_extraction.events}
        if not reaction_time_extraction.events:
            reaction_time_anomaly_result = detect_reaction_time_anomalies(
                reaction_time_extraction, config=config
            )
            checks_dict["reaction_time_anomaly_check"] = reaction_time_anomaly_result.check
        else:
            if participant_id is None:
                alignment_reason = (
                    "RT checks were not evaluated because participant_id must be supplied to align "
                    "the extraction with the P300 arrays."
                )
            elif event_participant_ids != {participant_id}:
                alignment_reason = (
                    "RT checks were not evaluated because the extraction participant identity "
                    f"{sorted(event_participant_ids)!r} does not match P300 participant {participant_id!r}."
                )
            else:
                alignment_reason = None

            if alignment_reason is None:
                reaction_time_anomaly_result = detect_reaction_time_anomalies(
                    reaction_time_extraction, config=config
                )
                checks_dict["reaction_time_anomaly_check"] = reaction_time_anomaly_result.check
            else:
                checks_dict["reaction_time_anomaly_check"] = CheckResult(
                    passed=False,
                    measured_value=None,
                    threshold=config.additional_deception_checks.reaction_time_anomaly_modified_z_cutoff,
                    reason=alignment_reason,
                    status=CheckStatus.CONFIGURATION_UNRESOLVED,
                )
    else:
        checks_dict["reaction_time_anomaly_check"] = CheckResult(
            passed=False,
            measured_value=None,
            threshold=config.additional_deception_checks.reaction_time_anomaly_modified_z_cutoff,
            reason="Reaction-time anomaly check needs event-linked RT data.",
            status=CheckStatus.INSUFFICIENT_DATA,
        )
    rt_investigation_required = (
        (
            reaction_time_anomaly_result is not None
            and reaction_time_anomaly_result.check.status is CheckStatus.DETECTED
        )
        or initial_rt_difference_result.check.status is CheckStatus.DETECTED
    ) and config.countermeasure.deception_flag_on_detection
    countermeasure_result = evaluate_blink_countermeasure(blink_ratio_result, config=config)
    if countermeasure_result.status is BlinkCountermeasureStatus.INCONCLUSIVE:
        return RecognitionResult(
            result=RecognitionDecision.INCONCLUSIVE,
            checks_dict=checks_dict,
            recognition_rate=None,
            threshold=None,
            total_rounds=None,
            investigation_required=rt_investigation_required,
            blink_countermeasure_result=countermeasure_result,
            reaction_time_anomaly_result=reaction_time_anomaly_result,
            initial_reaction_time_difference_result=initial_rt_difference_result,
        )
    if countermeasure_result.status is not BlinkCountermeasureStatus.NOT_TRIGGERED:
        return RecognitionResult(
            result=None,
            checks_dict=checks_dict,
            recognition_rate=None,
            threshold=None,
            total_rounds=None,
            investigation_required=rt_investigation_required,
            blink_countermeasure_result=countermeasure_result,
            reaction_time_anomaly_result=reaction_time_anomaly_result,
            initial_reaction_time_difference_result=initial_rt_difference_result,
        )
    probe_count_check = evaluate_probe_count(len(probe_amplitudes), config)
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
    irrelevant_vs_irrelevant_check = evaluate_irrelevant_vs_irrelevant(
        irrelevant_dict,
        config=config,
        rng=rng,
        seed=seed,
    )
    investigation_required = (
        irrelevant_vs_irrelevant_check.status is CheckStatus.DETECTED
        or rt_investigation_required
    )
    checks_dict["irrelevance_vs_irrelevance_check"] = irrelevant_vs_irrelevant_check
    if (
        not probe_count_check.passed
        or not attention_check.passed
        or not recording_quality_check.passed
    ):
        return RecognitionResult(
            result=RecognitionDecision.INCONCLUSIVE,
            checks_dict=checks_dict,
            recognition_rate=None,
            threshold=None,
            total_rounds=None,
            investigation_required=investigation_required,
            blink_countermeasure_result=countermeasure_result,
            reaction_time_anomaly_result=reaction_time_anomaly_result,
            initial_reaction_time_difference_result=initial_rt_difference_result,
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
        blink_countermeasure_result=countermeasure_result,
        reaction_time_anomaly_result=reaction_time_anomaly_result,
        initial_reaction_time_difference_result=initial_rt_difference_result,
    )


def evaluate_probe_count(probe_count, config: ImprintConfig) -> CheckResult:
    minimum_probe_epochs = config.bootstrap.minimum_probe_epochs
    if probe_count < minimum_probe_epochs:
        return CheckResult(
            passed=False,
            measured_value=probe_count,
            threshold=minimum_probe_epochs,
            reason="number of probe epochs is less than minimum probe epochs threshold.",
        )
    else:
        return CheckResult(
            passed=True,
            measured_value=probe_count,
            threshold=minimum_probe_epochs,
            reason="number of probe epochs is sufficient.",
        )


def evaluate_recording_quality(quality_passed: bool) -> CheckResult:
    return CheckResult(
        passed=quality_passed,
        measured_value=None,
        threshold=None,
        reason=f"recording quality evaluation state:{quality_passed}",
    )


def evaluate_attention(
    target_amplitudes,
    irrelevance_amplitude,
    *,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> CheckResult:
    _validate_dependencies(config, rng, seed)
    bootstrap_result = bootstrap(
        target_amplitudes,
        irrelevance_amplitude,
        first_group_name="target",
        second_group_name="irrelevance",
        config=config,
        rng=rng,
        seed=int(seed),
    )
    attention_rate = evaluate_bootstrap(bootstrap_result)
    attention_threshold = config.attention_evaluation.attention_threshold
    attention_decision = True if attention_rate >= attention_threshold else False
    return CheckResult(
        passed=attention_decision,
        measured_value=attention_rate,
        threshold=attention_threshold,
        reason=f"attention probability :{attention_rate}",
    )


def evaluate_irrelevant_vs_irrelevant(
    irrelevance_dict: dict[str, list],
    *,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> CheckResult:
    _validate_dependencies(config, rng, seed)
    deception_checks_threshold = (
        config.additional_deception_checks.deception_checks_threshold
    )

    def insufficient(reason: str) -> CheckResult:
        return CheckResult(
            passed=False,
            measured_value=None,
            threshold=deception_checks_threshold,
            reason=reason,
            status=CheckStatus.INSUFFICIENT_DATA,
        )

    if not isinstance(irrelevance_dict, dict):
        return insufficient("Irrelevance measurements must be provided by stimulus item.")
    if len(irrelevance_dict) < 2:
        return insufficient("At least two Irrelevance items are required.")

    # Validate every item before starting any bootstrap round. This prevents a
    # malformed later item from being mistaken for a successful aggregate
    # check after earlier items have already been processed.
    for stimulus_id, amplitudes in irrelevance_dict.items():
        try:
            values = np.asarray(amplitudes)
        except (TypeError, ValueError):
            return insufficient(f"Irrelevance item {stimulus_id!r} has invalid measurements.")
        if values.ndim != 1 or values.size == 0:
            return insufficient(
                f"Irrelevance item {stimulus_id!r} must contain a non-empty one-dimensional measurement group."
            )
        if not np.issubdtype(values.dtype, np.number) or np.issubdtype(
            values.dtype, np.complexfloating
        ):
            return insufficient(
                f"Irrelevance item {stimulus_id!r} measurements must be real numeric values."
            )
        if not np.all(np.isfinite(values)):
            return insufficient(
                f"Irrelevance item {stimulus_id!r} measurements must all be finite."
            )

    for key_1, value_1 in irrelevance_dict.items():
        first_amplitude = value_1
        second_amplitude = []
        for key_2, value_2 in irrelevance_dict.items():
            if key_2 == key_1:
                continue
            second_amplitude += value_2
        bootstrap_result = bootstrap(
            first_amplitude,
            second_amplitude,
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
                    f"the {key_1}'s response is higher than all other irrelevant "
                    "photos' responses."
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


def detect_reaction_time_anomalies(
    extraction: ReactionTimeExtraction,
    *,
    config: ImprintConfig,
) -> ReactionTimeAnomalyResult:
    """Run the independent Task 25 RT anomaly screen for one participant."""
    return evaluate_reaction_time_anomalies(extraction, config=config)


def evaluate_initial_reaction_time_difference(
    extraction: ReactionTimeExtraction | None = None,
    *,
    config: ImprintConfig,
    participant_id: str | None = None,
) -> InitialReactionTimeDifferenceResult:
    """Evaluate the provisional participant-level Probe/Irrelevance RT check."""
    return evaluate_initial_rt_difference(
        extraction,
        config=config,
        participant_id=participant_id,
        require_participant_identity=extraction is not None,
    )
