import numpy as np
import pytest

from imprint.analysis.bootstrap import bootstrap as task18_bootstrap
from imprint.analysis.data_preparation import data_preparation
from imprint.analysis.p300 import P300Measurement, P300MeasurementSet
from imprint.analysis.results import (
    BootstrapResult,
    BootstrapRoundResult,
    CheckResult,
    CheckStatus,
    RecognitionDecision,
)
from imprint.analysis.recognition import (
    calculate_recognition_decision,
    evaluate_irrelevant_vs_irrelevant,
)
from imprint.config import load_config
from imprint.core import EventLabel

NO_BLINKS = CheckResult(
    passed=True, measured_value=0.0, threshold=0.10, reason="", status=CheckStatus.PASSED
)


def _config(*, threshold=0.99, iterations=None):
    overrides = {"additional_deception_checks": {"deception_checks_threshold": threshold}}
    if iterations is not None:
        overrides["bootstrap"] = {"iterations": iterations}
    return load_config(overrides=overrides)


def _measurement(stimulus_id, category, amplitude, trial_id):
    return P300Measurement(
        participant_id="participant-1",
        trial_id=trial_id,
        stimulus_id=stimulus_id,
        block_id="block-1",
        event_type=category,
        event_sample_index=100,
        epoch_index=0,
        channel="Pz",
        window_start_s=0.3,
        window_end_s=0.6,
        sample_count=30,
        p300_amplitude_v=amplitude,
    )


def _fixed_bootstrap_result(rate, rounds=1000):
    positive_rounds = round(rate * rounds)
    return BootstrapResult(
        rounds=tuple(
            BootstrapRoundResult(
                round_number=index + 1,
                first_mean=1.0,
                second_mean=0.0,
                difference=1.0,
                first_exceeds_second=index < positive_rounds,
            )
            for index in range(rounds)
        ),
        iterations=rounds,
        seed=1,
        sample_count_per_group=1,
        resampling_method="without_replacement",
    )


def test_compares_every_item_against_all_remaining_irrelevance_measurements(monkeypatch):
    calls = []

    def fake_bootstrap(first, second, **kwargs):
        calls.append((list(first), list(second), kwargs["first_group_name"], kwargs["second_group_name"]))
        return object()

    monkeypatch.setattr("imprint.analysis.recognition.bootstrap", fake_bootstrap)
    monkeypatch.setattr("imprint.analysis.recognition.evaluate_bootstrap", lambda _: 0.5)

    result = evaluate_irrelevant_vs_irrelevant(
        {"item-a": [1.0], "item-b": [2.0, 3.0], "item-c": [4.0, 5.0, 6.0]},
        config=_config(),
        rng=np.random.default_rng(10),
        seed=10,
    )

    assert result.passed is True
    assert result.status is CheckStatus.PASSED
    assert [call[:2] for call in calls] == [
        ([1.0], [2.0, 3.0, 4.0, 5.0, 6.0]),
        ([2.0, 3.0], [1.0, 4.0, 5.0, 6.0]),
        ([4.0, 5.0, 6.0], [1.0, 2.0, 3.0]),
    ]
    assert calls[0][2:] == ("item-a", "other_irrelevant_photos_not_item-a")


@pytest.mark.parametrize(
    ("rate", "passed"),
    [(0.989, True), (0.99, False), (0.991, False)],
)
def test_uses_inclusive_0_99_bootstrap_exceedance_cutoff(monkeypatch, rate, passed):
    monkeypatch.setattr(
        "imprint.analysis.recognition.bootstrap",
        lambda *args, **kwargs: _fixed_bootstrap_result(rate),
    )

    result = evaluate_irrelevant_vs_irrelevant(
        {"item-a": [1.0], "item-b": [0.0]},
        config=_config(threshold=0.99),
        rng=np.random.default_rng(11),
        seed=11,
    )

    assert result.passed is passed
    assert result.status is (
        CheckStatus.PASSED if passed else CheckStatus.DETECTED
    )
    assert result.threshold == pytest.approx(0.99)
    if not passed:
        assert result.measured_value == pytest.approx(rate)


def test_bootstrap_sampling_is_balanced_and_repeatable_for_same_rng_seed(monkeypatch):
    config = _config(iterations=40)
    groups = {"small-item": [3.0, 4.0], "remaining": [0.0, 1.0, 2.0, 5.0]}

    observed_rates = []
    from imprint.analysis.bootstrap import evaluate_bootstrap as original_evaluate

    def capture_rate(result):
        observed_rates.append(original_evaluate(result))
        return observed_rates[-1]

    monkeypatch.setattr("imprint.analysis.recognition.evaluate_bootstrap", capture_rate)
    first = evaluate_irrelevant_vs_irrelevant(
        groups, config=config, rng=np.random.default_rng(12), seed=12
    )
    first_rates = observed_rates[:]
    observed_rates.clear()
    second = evaluate_irrelevant_vs_irrelevant(
        groups, config=config, rng=np.random.default_rng(12), seed=12
    )
    second_rates = observed_rates[:]

    assert first == second
    assert first_rates == second_rates
    direct = task18_bootstrap(
        groups["small-item"],
        groups["remaining"],
        "small-item",
        "remaining",
        config=config,
        rng=np.random.default_rng(12),
        seed=12,
    )
    assert direct.sample_count_per_group == 2
    assert direct.resampling_method == "with_replacement"


@pytest.mark.parametrize(
    "groups",
    [
        {},
        {"only-item": [1.0]},
        {"item-a": [], "item-b": [1.0]},
        {"item-a": [1.0], "item-b": []},
    ],
)
def test_empty_or_insufficient_groups_fail_without_bootstrapping(monkeypatch, groups):
    monkeypatch.setattr(
        "imprint.analysis.recognition.bootstrap",
        lambda *args, **kwargs: pytest.fail("bootstrap must not run for insufficient data"),
    )

    result = evaluate_irrelevant_vs_irrelevant(
        groups, config=_config(), rng=np.random.default_rng(13), seed=13
    )

    assert result.passed is False
    assert result.status is CheckStatus.INSUFFICIENT_DATA
    assert result.measured_value is None
    assert result.threshold == pytest.approx(0.99)
    assert result.reason


@pytest.mark.parametrize("groups", [None, [], {"": [1.0], "item-b": [2.0]}])
def test_invalid_group_container_or_item_id_returns_insufficient_data(monkeypatch, groups):
    monkeypatch.setattr(
        "imprint.analysis.recognition.bootstrap",
        lambda *args, **kwargs: pytest.fail("invalid group input must not be bootstrapped"),
    )

    result = evaluate_irrelevant_vs_irrelevant(
        groups, config=_config(), rng=np.random.default_rng(18), seed=18
    )

    assert result.passed is False
    assert result.status is CheckStatus.INSUFFICIENT_DATA
    assert result.measured_value is None
    assert result.reason


@pytest.mark.parametrize(
    "bad_group",
    [
        [np.nan],
        [np.inf],
        ["not-a-number"],
        [1.0 + 2.0j],
        [[1.0, 2.0]],
    ],
)
def test_invalid_measurements_fail_safely_before_any_bootstrap(monkeypatch, bad_group):
    monkeypatch.setattr(
        "imprint.analysis.recognition.bootstrap",
        lambda *args, **kwargs: pytest.fail("invalid measurements must not be bootstrapped"),
    )

    result = evaluate_irrelevant_vs_irrelevant(
        {"item-a": bad_group, "item-b": [0.0]},
        config=_config(),
        rng=np.random.default_rng(14),
        seed=14,
    )

    assert result.passed is False
    assert result.status is CheckStatus.INSUFFICIENT_DATA
    assert result.measured_value is None


def test_target_measurements_are_not_included_in_irrelevance_groups(monkeypatch):
    measurement_set = P300MeasurementSet(
        measurements=(
            _measurement("item-a", EventLabel.IRRELEVANCE, 1.0, "trial-a"),
            _measurement("item-b", EventLabel.IRRELEVANCE, 2.0, "trial-b"),
            _measurement("target", EventLabel.TARGET, 1000.0, "trial-target"),
        ),
        exclusions=(),
    )
    _, _, _, irrelevance_by_item = data_preparation(measurement_set)
    calls = []

    def fake_bootstrap(first, second, **kwargs):
        calls.append((list(first), list(second), kwargs["first_group_name"]))
        return object()

    monkeypatch.setattr("imprint.analysis.recognition.bootstrap", fake_bootstrap)
    monkeypatch.setattr("imprint.analysis.recognition.evaluate_bootstrap", lambda _: 0.0)

    evaluate_irrelevant_vs_irrelevant(
        irrelevance_by_item,
        config=_config(),
        rng=np.random.default_rng(15),
        seed=15,
    )

    assert calls == [
        ([1.0], [2.0], "item-a"),
        ([2.0], [1.0], "item-b"),
    ]


def test_irrelevance_check_is_reported_separately_from_main_recognition_rate():
    result = calculate_recognition_decision(
        probe_amplitudes=[100e-6] * 10,
        irrelevant_amplitudes=[10e-6, 0.0],
        irrelevant_dict={"item-a": [10e-6], "item-b": [0.0]},
        target_amplitude=[100e-6] * 10,
        recording_quality=True,
        config=_config(),
        blink_check=NO_BLINKS,
        rng=np.random.default_rng(16),
        seed=16,
    )

    irrelevance_check = result.checks_dict["irrelevance_vs_irrelevance_check"]
    assert irrelevance_check is not None
    assert irrelevance_check.passed is False
    assert irrelevance_check.status is CheckStatus.DETECTED
    assert result.investigation_required is True
    assert result.recognition_rate == pytest.approx(1.0)
    assert result.result is RecognitionDecision.RECOGNISE


def test_insufficient_irrelevance_data_is_reported_without_detection_flag():
    result = calculate_recognition_decision(
        probe_amplitudes=[100e-6] * 10,
        irrelevant_amplitudes=[0.0] * 10,
        irrelevant_dict={"only-item": [0.0]},
        target_amplitude=[100e-6] * 10,
        recording_quality=True,
        config=_config(),
        blink_check=NO_BLINKS,
        rng=np.random.default_rng(17),
        seed=17,
    )

    irrelevance_check = result.checks_dict["irrelevance_vs_irrelevance_check"]
    assert irrelevance_check is not None
    assert irrelevance_check.status is CheckStatus.INSUFFICIENT_DATA
    assert irrelevance_check.passed is False
    assert result.investigation_required is False
    assert result.recognition_rate == pytest.approx(1.0)


def test_existing_checkresult_constructor_remains_backward_compatible():
    positional = CheckResult(True, 0.75, 0.99, "legacy positional call")
    keyword = CheckResult(
        passed=False,
        measured_value=None,
        threshold=None,
        reason="legacy keyword call",
    )

    assert positional.status is None
    assert positional.passed is True
    assert keyword.status is None
    assert keyword.passed is False
