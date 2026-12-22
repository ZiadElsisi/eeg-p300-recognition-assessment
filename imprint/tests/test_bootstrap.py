"""Behavior and input-contract tests for the equal-count bootstrap."""

import numpy as np
import pytest

from imprint.analysis.bootstrap import bootstrap, evaluate_bootstrap
from imprint.config import load_config


def test_equalized_groups_use_the_smaller_count_and_return_round_results():
    """Verify that both groups use the smaller sample count and that
    all bootstrap rounds return correctly calculated and stored results.
       """
    config = load_config(overrides={"bootstrap": {"iterations": 7}})

    result = bootstrap(
        [1.0, 2.0],
        [0.0, 1.0, 2.0, 3.0],
        "probe",
        "irrelevance",
        config=config,
        rng=np.random.default_rng(10),
        seed=10,
    )

    assert result.iterations == 7
    assert result.seed == 10
    assert result.resampling_method == "without_replacement"
    assert result.sample_count_per_group == 2
    assert tuple(round_.round_number for round_ in result.rounds) == tuple(range(1, 8))
    assert all(round_.first_mean == pytest.approx(1.5) for round_ in result.rounds)
    assert all(round_.difference == pytest.approx(round_.first_mean - round_.second_mean) for round_ in result.rounds)
    assert evaluate_bootstrap(result) == pytest.approx(
        sum(round_.first_exceeds_second for round_ in result.rounds) / 7
    )


def test_equalize_samples_must_remain_enabled_for_equal_count_bootstrap():
    """Verify that the configuration rejects disabling equal-count
       sampling, since it is required by the current bootstrap method.
       """
    with pytest.raises(ValueError, match="must be true"):
        load_config(overrides={
            "bootstrap": {"equalize_samples": False},
        })
def test_group_counts_stay_equal_when_equalize_samples_is_false():
    # The setting is accepted but not read: every round uses the smaller group's size.
    config = load_config(overrides={
        "bootstrap": {"equalize_samples": False, "iterations": 5},
    })
    result = bootstrap(
        [1.0, 2.0],
        [3.0, 4.0, 5.0],
        "probe",
        "irrelevance",
        config=config,
        rng=np.random.default_rng(1),
        seed=1,
    )
    assert result.sample_count_per_group == 2


def test_without_replacement_matches_the_injected_random_stream():
    """Verify that bootstrap uses the caller-provided random generator
     and selects amplitudes without replacement in the expected order.
     """
    config = load_config(overrides={"bootstrap": {"iterations": 5}})
    # using the same seed with the same random generator type produces the same sequence of random choices.
    seed = 12
    reference_rng = np.random.default_rng(seed)
    # We will make the same random selections that we expect bootstrap() to make, then compare the results.
    expected_second_means = [] # We create an empty list to store the expected mean of the Irrelevance group in each round.
    for _ in range(config.bootstrap.iterations):
        # simulate the choosing amplitudes from probe but since the probe is the smaller list then each time we choose the whole list and calculate the same mean
        reference_rng.choice([10.0, 20.0], size=2, replace=False)
        # at each iteration choose 2 amplitudes and calculate their mean " one iteration --> 1 bootstrap result "
        expected_second_means.append(
            float(np.mean(reference_rng.choice([1.0, 2.0, 3.0, 4.0], size=2, replace=False)))
        )

    result = bootstrap(
        [10.0, 20.0],
        [1.0, 2.0, 3.0, 4.0],
        "probe",
        "irrelevance",
        config=config,
        rng=np.random.default_rng(seed), # same generator and same seed then expected to be same sequence of the irrelevant.
        seed=seed,
    )

    assert tuple(round_.second_mean for round_ in result.rounds) == tuple(expected_second_means) # are the two tuples symmetric? "they should be!"
    assert all(round_.first_mean == pytest.approx(15.0) for round_ in result.rounds) # probe mean should be the same value (=15) in all iterations.


def test_same_injected_seed_reproduces_rounds():
    """Verify that identical inputs, configuration, and random seeds
        produce identical bootstrap results.
        """
    config = load_config(overrides={"bootstrap": {"iterations": 6}})
    kwargs = {
        "first_amplitudes": [1.0, 4.0, 7.0],
        "second_amplitudes": [0.0, 2.0, 3.0, 5.0],
        "first_group_name": "probe",
        "second_group_name": "irrelevance",
        "config": config,
        "seed": 13,
    }

    first = bootstrap(**kwargs, rng=np.random.default_rng(13))
    second = bootstrap(**kwargs, rng=np.random.default_rng(13))

    assert first == second


@pytest.mark.parametrize(
    "values, error, message",
    [
        ([], ValueError, "cannot be empty"),
        ([[1.0, 2.0]], ValueError, "one-dimensional"),
        ([1.0, np.nan], ValueError, "NaN or infinity"),
        ([1.0, np.inf], ValueError, "NaN or infinity"),
        ([1.0 + 2.0j], TypeError, "real numeric values"),
        (["one", "two"], TypeError, "real numeric values"),
    ],
)
def test_invalid_amplitude_groups_are_rejected(values, error, message):
    """Verify that bootstrap rejects empty, multidimensional, non-finite,
        complex, or non-numeric amplitude inputs.
        """
    config = load_config(overrides={"bootstrap": {"iterations": 2}})

    with pytest.raises(error, match=message):
        bootstrap(
            values,
            [1.0, 2.0],
            "first",
            "second",
            config=config,
            rng=np.random.default_rng(14),
            seed=14,
        )


def test_both_resampling_methods_are_supported_by_config():
    assert load_config(overrides={
        "bootstrap": {"resampling_method": "without_replacement"},
    }).bootstrap.resampling_method == "without_replacement"
    assert load_config(overrides={
        "bootstrap": {"resampling_method": "with_replacement"},
    }).bootstrap.resampling_method == "with_replacement"


def test_unknown_resampling_method_is_rejected_by_config():
    with pytest.raises(ValueError, match="without_replacement.*with_replacement"):
        load_config(overrides={
            "bootstrap": {"resampling_method": "sometimes"},
        })


def test_with_replacement_matches_the_injected_random_stream():
    config = load_config(overrides={
        "bootstrap": {"iterations": 5, "resampling_method": "with_replacement"},
    })
    seed = 12
    reference_rng = np.random.default_rng(seed)
    expected_first_means = []
    expected_second_means = []
    for _ in range(config.bootstrap.iterations):
        expected_first_means.append(
            float(np.mean(reference_rng.choice([10.0, 20.0], size=2, replace=True)))
        )
        expected_second_means.append(
            float(np.mean(reference_rng.choice([1.0, 2.0, 3.0, 4.0], size=2, replace=True)))
        )

    result = bootstrap(
        [10.0, 20.0],
        [1.0, 2.0, 3.0, 4.0],
        "probe",
        "irrelevance",
        config=config,
        rng=np.random.default_rng(seed),
        seed=seed,
    )

    assert result.resampling_method == "with_replacement"
    assert tuple(round_.first_mean for round_ in result.rounds) == tuple(expected_first_means)
    assert tuple(round_.second_mean for round_ in result.rounds) == tuple(expected_second_means)


@pytest.mark.parametrize(
    "kwargs, error, message",
    [
        ({"config": object()}, TypeError, "ImprintConfig"),
        ({"rng": object()}, TypeError, "numpy.random.Generator"),
        ({"seed": -1}, ValueError, "non-negative integer"),
        ({"seed": True}, ValueError, "non-negative integer"),
    ],
)
def test_invalid_injected_dependencies_and_seed_are_rejected(kwargs, error, message):
    """Verify that bootstrap rejects invalid configuration objects,
        random generators, and negative or boolean seed values.
        """
    config = load_config(overrides={"bootstrap": {"iterations": 2}})
    arguments = {
        "first_amplitudes": [1.0, 2.0],
        "second_amplitudes": [0.0, 3.0],
        "first_group_name": "first",
        "second_group_name": "second",
        "config": config,
        "rng": np.random.default_rng(15),
        "seed": 15,
    }
    arguments.update(kwargs)

    with pytest.raises(error, match=message):
        bootstrap(**arguments)
