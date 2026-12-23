"""Behavior and injected-dependency tests for recognition decisions."""

import numpy as np
import pytest

from imprint.analysis.recognition import calculate_recognition_decision
from imprint.analysis.results import CheckResult, CheckStatus, RecognitionDecision
from imprint.config import load_config

NO_BLINKS = CheckResult(
    passed=True, measured_value=0.0, threshold=0.10, reason="", status=CheckStatus.PASSED
)


def _calculate(
    *,
    probe_amplitudes,
    irrelevant_amplitudes,
    target_amplitudes,
    recording_quality=True,
    irrelevant_dict=None,
    config=None,
    seed=41,
    blink_check=NO_BLINKS,
):
    config = config or load_config(overrides={"bootstrap": {"iterations": 40}})
    if irrelevant_dict is None:
        irrelevant_dict = {
            "irrelevance-a": list(irrelevant_amplitudes),
            "irrelevance-b": list(irrelevant_amplitudes),
        }
    return calculate_recognition_decision(
        probe_amplitudes,
        irrelevant_amplitudes,
        irrelevant_dict,
        target_amplitudes,
        recording_quality,
        config=config,
        blink_check=blink_check,
        rng=np.random.default_rng(seed),
        seed=seed,
    )


def test_probe_higher_than_irrelevance_returns_recognise():
    """validate that the recognition result is Recognize when the recognition rate is more than the threshold.
    in this test:
    probe mean in each iteration is greater than the irrelevant mean which result in recognition rate = 1."""
    config = load_config(overrides={"bootstrap": {"iterations": 12}})
    result = _calculate(
        probe_amplitudes=[2e-6] * 10,
        irrelevant_amplitudes=[1e-6] * 10,
        target_amplitudes=[3e-6] * 10,
        config=config,
    )

    assert result.result is RecognitionDecision.RECOGNISE
    assert result.recognition_rate == 1.0
    assert result.threshold == config.bootstrap.recognition_threshold
    assert result.total_rounds == config.bootstrap.iterations
    assert result.checks_dict["probe_count_check"].passed
    assert result.checks_dict["attention_check"].passed
    assert not result.investigation_required


def test_probe_not_higher_than_irrelevance_returns_not_recognise():
    """validate that the recognition result is Not Recognize when the recognition rate is less than the threshold.
    in this test:
    probe mean in each iteration is smaller than the irrelevant mean which result in recognition rate = 0."""
    result = _calculate(
        probe_amplitudes=[1e-6] * 10,
        irrelevant_amplitudes=[2e-6] * 10,
        target_amplitudes=[3e-6] * 10,
    )

    assert result.result is RecognitionDecision.NOT_RECOGNISE
    assert result.recognition_rate == 0.0


def test_configured_recognition_threshold_controls_decision_boundary():
    """checks whether the recognition threshold configured in Imprint actually controls the final recognition decision.
    in this test:
    probe mean in each iteration is smaller than the irrelevant mean which result in recognition rate = 0."""
    shared = {
        "probe_amplitudes": [1e-6] * 10,
        "irrelevant_amplitudes": [2e-6] * 10,
        "target_amplitudes": [3e-6] * 10,
    }
    at_zero = _calculate(
        **shared,
        config=load_config(overrides={
            "bootstrap": {"iterations": 5, "recognition_threshold": 0.0},
        }),
    )
    above_zero = _calculate(
        **shared,
        config=load_config(overrides={
            "bootstrap": {"iterations": 5, "recognition_threshold": 0.01},
        }),
    )

    assert at_zero.recognition_rate == above_zero.recognition_rate == 0.0
    assert at_zero.result is RecognitionDecision.RECOGNISE # since at_zero.recognition_rate>=0
    assert above_zero.result is RecognitionDecision.NOT_RECOGNISE # since above_zero.recognition_rate<0.01


@pytest.mark.parametrize(
    "overrides, probe_count, quality, target, expected_failed_check",
    [
        ({"bootstrap": {"minimum_probe_epochs": 11}}, 10, True, 3e-6, "probe_count_check"),
        ({}, 10, False, 3e-6, "recording_quality_check"),
        ({"attention_evaluation": {"attention_threshold": 0.9}}, 10, True, 0.5e-6, "attention_check"),
    ],
)
def test_failed_eligibility_or_attention_gate_returns_inconclusive(
    overrides, probe_count, quality, target, expected_failed_check
):
    """Checks that the decision becomes INCONCLUSIVE if the minimum Probe epoch requirement,recording quality check, or attention check fails.
It also verifies that the recognition rate and total bootstrap rounds are None, meaning that no recognition calculation was performed."""
    config = load_config(overrides={
        "bootstrap": {"iterations": 8},
        **overrides,
    })
    result = _calculate(
        probe_amplitudes=[2e-6] * probe_count,
        irrelevant_amplitudes=[1e-6] * 10,
        target_amplitudes=[target] * 10,
        recording_quality=quality,
        config=config,
    )

    assert result.result is RecognitionDecision.INCONCLUSIVE
    assert result.recognition_rate is None
    assert result.total_rounds is None
    assert not result.checks_dict[expected_failed_check].passed


def test_dominant_irrelevance_item_sets_investigation_flag():
    """Checks that if one Irrelevance item produces a much higher P300 amplitude than the others, the system flags the result for further investigation, even if the final decision is RECOGNISE."""
    result = _calculate(
        probe_amplitudes=[2e-6] * 10,
        irrelevant_amplitudes=[1e-6] * 10,
        target_amplitudes=[3e-6] * 10,
        irrelevant_dict={"distinct-item": [4e-6] * 5, "ordinary-item": [1e-6] * 5},
    )

    assert result.result is RecognitionDecision.RECOGNISE
    assert result.investigation_required
    assert not result.checks_dict["irrelevance_vs_irrelevance_check"].passed


def test_same_config_and_injected_seed_produce_same_decision_result():
    """Checks that using the same inputs, configuration, and random seed produces exactly the same recognition result, ensuring reproducibility."""
    config = load_config(overrides={"bootstrap": {"iterations": 15}})
    inputs = {
        "probe_amplitudes": [1e-6, 2e-6, 3e-6, 4e-6] * 3,
        "irrelevant_amplitudes": [0.5e-6, 1e-6, 1.5e-6, 2e-6] * 3,
        "target_amplitudes": [3e-6] * 10,
        "config": config,
    }

    first = _calculate(**inputs, seed=52)
    second = calculate_recognition_decision(
        inputs["probe_amplitudes"],
        inputs["irrelevant_amplitudes"],
        {
            "irrelevance-a": inputs["irrelevant_amplitudes"],
            "irrelevance-b": inputs["irrelevant_amplitudes"],
        },
        inputs["target_amplitudes"],
        True,
        config=config,
        blink_check=NO_BLINKS,
        rng=np.random.default_rng(52),
        seed=52,
    )

    assert first == second


def test_recognition_requires_validated_config_rng_and_integer_seed():
    """Checks that calculate_recognition_decision() rejects invalid inputs, such as an incorrect configuration type, an invalid random number generator, or a Boolean value used as a seed."""
    config = load_config()
    shared = {
        "probe_amplitudes": [1e-6] * 10,
        "irrelevant_amplitudes": [0.5e-6] * 10,
        "irrelevant_dict": {"a": [0.5e-6], "b": [0.5e-6]},
        "target_amplitude": [2e-6] * 10,
        "recording_quality": True,
    }
    with pytest.raises(TypeError, match="ImprintConfig"):
        calculate_recognition_decision(
            **shared,
            config=object(),
            blink_check=NO_BLINKS,
            rng=np.random.default_rng(1),
            seed=1,
        )
    with pytest.raises(TypeError, match="numpy.random.Generator"):
        calculate_recognition_decision(
            **shared,
            config=config,
            blink_check=NO_BLINKS,
            rng=object(),
            seed=1,
        )
    with pytest.raises(ValueError, match="non-negative integer"):
        calculate_recognition_decision(
            **shared,
            config=config,
            blink_check=NO_BLINKS,
            rng=np.random.default_rng(1),
            seed=True,
        )


@pytest.mark.parametrize("status, decision", [
    (CheckStatus.DETECTED, RecognitionDecision.INCONCLUSIVE),
    (CheckStatus.INSUFFICIENT_DATA, None),
])
def test_a_blink_check_that_does_not_pass_stops_the_decision(status, decision):
    blink_check = CheckResult(
        passed=False, measured_value=None, threshold=0.10, reason="", status=status
    )

    result = _calculate(
        probe_amplitudes=[2e-6] * 10,
        irrelevant_amplitudes=[1e-6] * 10,
        target_amplitudes=[3e-6] * 10,
        blink_check=blink_check,
    )

    assert result.result is decision
    assert result.checks_dict == {"blink_check": blink_check}
    assert result.recognition_rate is None
    assert result.investigation_required is False


def test_a_passed_blink_check_is_reported_with_the_other_checks():
    result = _calculate(
        probe_amplitudes=[2e-6] * 10,
        irrelevant_amplitudes=[1e-6] * 10,
        target_amplitudes=[3e-6] * 10,
    )
    assert result.result is RecognitionDecision.RECOGNISE
    assert result.checks_dict["blink_check"] is NO_BLINKS
    assert "attention_check" in result.checks_dict
