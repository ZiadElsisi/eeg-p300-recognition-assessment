import numpy as np
from imprint.analysis.results import BootstrapResult, BootstrapRoundResult
from imprint.config.settings import ImprintConfig


def _validate_amplitudes(amplitudes, group_name: str) -> np.ndarray:
    """Return a validated one-dimensional array of finite real amplitudes."""
    # Convert the amplitude list into a NumPy array for validation
    amplitudes_array = np.asarray(amplitudes)
    # Check that the array is one-dimensional
    if amplitudes_array.ndim != 1:
        raise ValueError(
            f"{group_name} amplitudes must be one-dimensional."
        )

    if not np.issubdtype(amplitudes_array.dtype, np.number) or np.issubdtype(
        amplitudes_array.dtype, np.complexfloating
    ):
        raise TypeError(
            f"{group_name} amplitudes must contain real numeric values."
        )

    # Check that the array is not empty
    if amplitudes_array.size == 0:
        raise ValueError(
            f"{group_name} amplitudes cannot be empty."
        )

    # Check that all values are finite
    if not np.all(np.isfinite(amplitudes_array)):
        raise ValueError(
            f"{group_name} amplitudes cannot contain NaN or infinity."
        )
    return amplitudes_array

def bootstrap(
    first_amplitudes,
    second_amplitudes,
    first_group_name,
    second_group_name,
    *,
    config: ImprintConfig,
    rng: np.random.Generator,
    seed: int,
) -> BootstrapResult:
    """
    Compare two amplitude groups using caller-provided settings and RNG.

    The caller injects the validated config and an already planned random
    stream. This keeps bootstrap independent of global config loading and lets
    an experiment control reproducibility and stream isolation. ``seed`` is
    recorded as provenance only; this function never creates or reseeds RNG.

    The method performs the following steps:

    1. Validates the configuration, random generator, and seed.
    2. Reads the bootstrap settings from the supplied configuration,
       including the number of iterations and the resampling method.
    3. Validates the amplitude values in both groups.
    4. Determines the smaller group's sample count. Every round draws this
       same number of amplitudes from each group, preserving the original
       equal-count comparison.
    5. Repeats the following steps for the configured number of iterations:
       - Randomly selects the same number of amplitudes from each group
         without replacement, using the supplied RNG.
       - Calculates the mean amplitude of each selected group.
       - Calculates the difference between the two means
         (first mean - second mean).
       - Checks whether the first group's mean is greater than the
         second group's mean.
       - Stores the results of the round in a BootstrapRoundResult object.
    6. Converts the collected round results from a mutable list into an
       immutable tuple.

    Finally, returns a BootstrapResult containing all round results,
    the number of iterations, the seed recorded for provenance, the
    sample count per group, and the resampling method used.

    The supplied RNG controls the actual random draws. This function does
    not create or reseed the random generator.
    """
    if not isinstance(config, ImprintConfig):
        raise TypeError("config must be a validated ImprintConfig")
    if not isinstance(rng, np.random.Generator):
        raise TypeError("rng must be a numpy.random.Generator")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("seed provenance must be a non-negative integer")

    # Read settings per call so callers can use different validated configs
    # without changing hidden module state.
    iterations = config.bootstrap.iterations
    resampling_method = config.bootstrap.resampling_method
    if resampling_method == "without_replacement":
        replace_decision = False
    elif resampling_method == "with_replacement":
        replace_decision = True
    else:
        raise ValueError(
            "bootstrap.resampling_method must be 'without_replacement' or 'with_replacement'"
        )

    first_values = _validate_amplitudes(first_amplitudes, first_group_name)
    second_values = _validate_amplitudes(second_amplitudes, second_group_name)
    # Keep each round balanced at the smaller group's observed sample count.
    n_samples = min(len(first_values), len(second_values))

    bootstrap_rounds_results = []
    for round_number in range(1, iterations + 1):
        n_first_amplitudes = rng.choice(
            first_values, size=n_samples, replace=replace_decision
        )
        n_second_amplitudes = rng.choice(
            second_values, size=n_samples, replace=replace_decision
        )
        first_mean = np.mean(n_first_amplitudes)
        second_mean = np.mean(n_second_amplitudes)
        difference = first_mean - second_mean
        first_exceeds_second = difference > 0
        bootstrap_rounds_results.append(BootstrapRoundResult(
            round_number=round_number,
            first_mean=float(first_mean),
            second_mean=float(second_mean),
            difference=float(difference),
            first_exceeds_second=first_exceeds_second,
        ))
    return BootstrapResult(
        rounds=tuple(bootstrap_rounds_results),
        iterations=iterations,
        seed=int(seed),
        sample_count_per_group=n_samples,
        resampling_method=str(resampling_method),
    )


def evaluate_bootstrap(
    bootstrap_result: BootstrapResult,
):
    freq = sum(round_result.first_exceeds_second for round_result in bootstrap_result.rounds)
    if not len(bootstrap_result.rounds):
        raise ValueError("Bootstrap result contains no rounds.")
    rate = freq / len(bootstrap_result.rounds)
    return rate
