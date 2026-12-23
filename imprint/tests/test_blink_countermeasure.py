from dataclasses import replace

import numpy as np
import pytest
from scipy.stats import fisher_exact

from imprint.analysis.blink import BlinkRatioResult, CategoryBlinkRatio
from imprint.analysis.blink_countermeasure import (
    BlinkCountermeasureStatus,
    evaluate_blink_countermeasure,
)
from imprint.analysis.recognition import calculate_recognition_decision
from imprint.analysis.results import RecognitionDecision
from imprint.config import load_config
from imprint.core import EventLabel


def _summary(category, positive, negative, unusable=0):
    eligible = positive + negative
    return CategoryBlinkRatio(
        category=category,
        blink_positive_epochs=positive,
        blink_negative_epochs=negative,
        unusable_epochs=unusable,
        eligible_epochs=eligible,
        blink_proportion=positive / eligible if eligible else None,
    )


def _blink_result(probe, irrelevance, target=(0, 0, 0)):
    p_pos, p_neg, p_unusable = probe
    i_pos, i_neg, i_unusable = irrelevance
    t_pos, t_neg, t_unusable = target
    p_ratio = p_pos / (p_pos + p_neg) if p_pos + p_neg else None
    i_ratio = i_pos / (i_pos + i_neg) if i_pos + i_neg else None
    difference = p_ratio - i_ratio if p_ratio is not None and i_ratio is not None else None
    return BlinkRatioResult(
        event_results=(),
        categories=(
            _summary(EventLabel.PROBE, p_pos, p_neg, p_unusable),
            _summary(EventLabel.IRRELEVANCE, i_pos, i_neg, i_unusable),
            _summary(EventLabel.TARGET, t_pos, t_neg, t_unusable),
        ),
        probe_minus_irrelevance_difference=difference,
        absolute_probe_irrelevance_difference=abs(difference) if difference is not None else None,
        threshold_uv=100.0,
        ratio_difference_threshold=0.10,
    )


def _config(alpha=0.05, alternative="greater"):
    return load_config(overrides={"blink_correction": {
        "fisher_significance_level": alpha,
        "fisher_test_alternative": alternative,
    }})


def test_both_conditions_return_inconclusive_and_construct_probe_irrelevance_table():
    result = evaluate_blink_countermeasure(
        _blink_result((20, 0, 2), (0, 20, 1), target=(100, 0, 0)),
        config=_config(),
    )

    assert result.status is BlinkCountermeasureStatus.INCONCLUSIVE
    assert result.recognition_decision is RecognitionDecision.INCONCLUSIVE
    assert result.contingency_table == ((20, 0), (0, 20))
    assert result.probe_minus_irrelevance_difference == 1.0
    assert result.difference_exceeds_threshold is True
    assert result.fisher_significant is True
    assert result.fisher_alternative == "greater"
    assert result.fisher_pvalue < result.fisher_alpha


def test_difference_alone_does_not_trigger_when_fisher_is_not_significant():
    result = evaluate_blink_countermeasure(
        _blink_result((8, 2, 4), (6, 4, 3)), config=_config()
    )

    assert result.probe_minus_irrelevance_difference == pytest.approx(0.2)
    assert result.difference_exceeds_threshold is True
    assert result.fisher_significant is False
    assert result.status is BlinkCountermeasureStatus.NOT_TRIGGERED
    assert result.recognition_decision is None


def test_exactly_point_one_difference_does_not_trigger_or_require_fisher_policy():
    result = evaluate_blink_countermeasure(
        _blink_result((100, 0, 8), (90, 10, 9)), config=_config()
    )

    assert result.probe_minus_irrelevance_difference == pytest.approx(0.10)
    assert result.difference_exceeds_threshold is False
    assert result.fisher_pvalue is None
    assert result.fisher_significant is None
    assert result.status is BlinkCountermeasureStatus.NOT_TRIGGERED
    assert result.recognition_decision is None


def test_negative_difference_does_not_trigger_and_skips_fisher_test():
    result = evaluate_blink_countermeasure(
        _blink_result((0, 20, 0), (20, 0, 0)), config=_config()
    )

    assert result.probe_minus_irrelevance_difference == -1.0
    assert result.contingency_table == ((0, 20), (20, 0))
    assert result.difference_exceeds_threshold is False
    assert result.fisher_pvalue is None
    assert result.fisher_significant is None
    assert result.status is BlinkCountermeasureStatus.NOT_TRIGGERED
    assert fisher_exact(result.contingency_table, alternative="greater").pvalue == pytest.approx(1.0)


def test_significant_fisher_result_does_not_trigger_when_difference_is_at_most_threshold():
    table = ((550, 450), (500, 500))
    assert fisher_exact(table, alternative="greater").pvalue < 0.05

    result = evaluate_blink_countermeasure(
        _blink_result((550, 450, 0), (500, 500, 0)), config=_config()
    )

    assert result.probe_minus_irrelevance_difference == pytest.approx(0.05)
    assert result.difference_exceeds_threshold is False
    assert result.fisher_pvalue is None
    assert result.status is BlinkCountermeasureStatus.NOT_TRIGGERED


def test_fewer_than_ten_eligible_trials_is_insufficient_data():
    result = evaluate_blink_countermeasure(
        _blink_result((9, 0, 0), (8, 2, 0)), config=_config()
    )

    assert result.status is BlinkCountermeasureStatus.INSUFFICIENT_DATA
    assert result.contingency_table is None
    assert result.fisher_pvalue is None
    assert "at least 10" in result.reason


def test_exactly_ten_eligible_trials_in_each_group_is_enough():
    result = evaluate_blink_countermeasure(
        _blink_result((10, 0, 0), (0, 10, 0)), config=_config()
    )

    assert result.status is BlinkCountermeasureStatus.INCONCLUSIVE
    assert result.contingency_table == ((10, 0), (0, 10))

@pytest.mark.parametrize("alternative", ["greater", "less", "two-sided"])
def test_fisher_uses_only_an_explicitly_configured_alternative(alternative):
    task23 = _blink_result((12, 8, 0), (8, 12, 0))
    result = evaluate_blink_countermeasure(task23, config=_config(alternative=alternative))

    assert result.fisher_alternative == alternative
    assert result.fisher_pvalue == pytest.approx(
        fisher_exact(((12, 8), (8, 12)), alternative=alternative).pvalue
    )


def test_zero_eligible_category_is_insufficient_and_does_not_run_fisher():
    result = evaluate_blink_countermeasure(
        _blink_result((0, 0, 20), (4, 6, 1)), config=_config()
    )

    assert result.status is BlinkCountermeasureStatus.INSUFFICIENT_DATA
    assert result.contingency_table is None
    assert result.fisher_pvalue is None
    assert result.recognition_decision is None


def test_missing_primary_category_is_insufficient_data():
    task23 = _blink_result((8, 2, 0), (2, 8, 0))
    incomplete = replace(
        task23,
        categories=tuple(item for item in task23.categories if item.category is not EventLabel.PROBE),
    )

    result = evaluate_blink_countermeasure(incomplete, config=_config())

    assert result.status is BlinkCountermeasureStatus.INSUFFICIENT_DATA
    assert result.contingency_table is None
    assert result.recognition_decision is None


def test_inconsistent_task23_proportion_and_raw_counts_are_rejected():
    task23 = _blink_result((8, 2, 0), (2, 8, 0))
    probe, irrelevance, target = task23.categories
    inconsistent = replace(
        task23,
        categories=(replace(probe, blink_proportion=0.9), irrelevance, target),
    )

    result = evaluate_blink_countermeasure(inconsistent, config=_config())

    assert result.status is BlinkCountermeasureStatus.INSUFFICIENT_DATA
    assert result.contingency_table is None
    assert result.fisher_pvalue is None


def test_missing_alpha_is_explicit_and_never_creates_a_decision():
    result = evaluate_blink_countermeasure(
        _blink_result((20, 0, 0), (0, 20, 0)),
        config=load_config(overrides={
            "blink_correction": {
                "fisher_significance_level": None,
                "fisher_test_alternative": None,
            }
        }),
    )

    assert result.status is BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED
    assert result.contingency_table == ((20, 0), (0, 20))
    assert result.fisher_pvalue is None
    assert result.fisher_alpha is None
    assert result.fisher_alternative is None
    assert result.fisher_significant is None
    assert result.recognition_decision is None


def test_missing_test_direction_is_explicit_and_never_runs_fisher():
    result = evaluate_blink_countermeasure(
        _blink_result((20, 0, 0), (0, 20, 0)),
        config=load_config(overrides={"blink_correction": {
            "fisher_significance_level": 0.05,
            "fisher_test_alternative": None,
        }}),
    )

    assert result.status is BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED
    assert result.fisher_pvalue is None
    assert result.fisher_alpha == 0.05
    assert result.fisher_significant is None
    assert "test alternative" in result.reason
    assert result.recognition_decision is None


def test_probe_comparison_disabled_by_config_is_unresolved():
    result = evaluate_blink_countermeasure(
        _blink_result((20, 0, 0), (0, 20, 0)),
        config=load_config(overrides={
            "blink_correction": {"compare_probe_irrelevance": False}
        }),
    )

    assert result.status is BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED
    assert result.recognition_decision is None


def test_task24_inconclusive_result_exposes_its_optional_recognition_decision():
    result = evaluate_blink_countermeasure(
        _blink_result((20, 0, 0), (0, 20, 0)), config=_config()
    )

    assert result.status is BlinkCountermeasureStatus.INCONCLUSIVE
    assert result.recognition_decision is RecognitionDecision.INCONCLUSIVE


def test_task24_unresolved_policy_does_not_supply_a_recognition_decision():
    result = evaluate_blink_countermeasure(
        _blink_result((20, 0, 0), (0, 20, 0)),
        config=load_config(overrides={
            "blink_correction": {
                "fisher_significance_level": None,
                "fisher_test_alternative": None,
            }
        }),
    )

    assert result.status is BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED
    assert result.recognition_decision is None


def test_task24_not_triggered_result_does_not_supply_a_recognition_decision():
    result = evaluate_blink_countermeasure(
        _blink_result((0, 10, 0), (0, 10, 0)), config=_config()
    )

    assert result.status is BlinkCountermeasureStatus.NOT_TRIGGERED
    assert result.recognition_decision is None


@pytest.mark.skip(reason="Blink checks are switched off in the pipeline and recognition.")
def test_recognition_workflow_applies_task24_inconclusive_gate_before_p300_decision():
    participant = calculate_recognition_decision(
        [], [], {}, [], True,
        config=_config(),
        rng=np.random.default_rng(9),
        seed=9,
        blink_ratio_result=_blink_result((20, 0, 0), (0, 20, 0)),
    )

    assert participant.result is RecognitionDecision.INCONCLUSIVE
    assert participant.recognition_rate is None
    assert participant.blink_countermeasure_result is not None
    assert participant.blink_countermeasure_result.status is BlinkCountermeasureStatus.INCONCLUSIVE


@pytest.mark.skip(reason="Blink checks are switched off in the pipeline and recognition.")
def test_recognition_workflow_withholds_decision_for_unresolved_task24_policy():
    participant = calculate_recognition_decision(
        [], [], {}, [], True,
        config=load_config(overrides={
            "blink_correction": {
                "fisher_significance_level": None,
                "fisher_test_alternative": None,
            }
        }),
        rng=np.random.default_rng(10),
        seed=10,
        blink_ratio_result=_blink_result((20, 0, 0), (0, 20, 0)),
    )

    assert participant.result is None
    assert participant.recognition_rate is None
    assert participant.blink_countermeasure_result is not None
    assert participant.blink_countermeasure_result.status is BlinkCountermeasureStatus.CONFIGURATION_UNRESOLVED


@pytest.mark.skip(reason="Blink checks are switched off in the pipeline and recognition.")
def test_not_triggered_blink_check_preserves_the_existing_p300_decision_path():
    participant = calculate_recognition_decision(
        [10e-6] * 10,
        [0.0] * 10,
        {"item-a": [0.0] * 5, "item-b": [0.0] * 5},
        [10e-6] * 10,
        True,
        config=load_config(),
        rng=np.random.default_rng(11),
        seed=11,
        blink_ratio_result=_blink_result((0, 10, 0), (0, 10, 0)),
    )

    assert participant.blink_countermeasure_result is not None
    assert participant.blink_countermeasure_result.status is BlinkCountermeasureStatus.NOT_TRIGGERED
    assert participant.recognition_rate is not None
    assert participant.result is RecognitionDecision.RECOGNISE
