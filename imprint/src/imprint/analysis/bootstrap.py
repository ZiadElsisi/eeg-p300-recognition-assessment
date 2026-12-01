import numpy as np
from imprint.src.imprint.analysis.results import BootstrapResult, BootstrapRoundResult
from imprint.src.imprint.config.loader import load_config

config = load_config()
# Bootstrap settings
iterations = config.bootstrap.iterations
equalize_samples = config.bootstrap.equalize_samples
resampling_method = config.bootstrap.resampling_method
# Reproducibility settings
seed = config.reproducibility.default_seed

def _validate_amplitudes(amplitudes, group_name: str):
    # Convert the amplitude list into a NumPy array for validation
    amplitudes_array = np.asarray(amplitudes)
    # Check that the array is one-dimensional
    if amplitudes_array.ndim != 1:
        raise ValueError(
            f"{group_name} amplitudes must be one-dimensional."
        )

    # Check that the array is numeric
    if not np.issubdtype(amplitudes_array.dtype, np.number):
        raise TypeError(
            f"{group_name} amplitudes must contain numeric values."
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

def bootstrap(
    first_amplitudes,
    second_amplitudes
,first_group_name,second_group_name) -> BootstrapResult:
    # Validate first amplitudes
    # Validate second amplitudes
    # choose the min of the first set and second set as the number of samples selected at each round : n
    # Create the random generator
    # preform the Rounds:
    # FOR round_number FROM 1 TO settings.iterations:
    # 1. Select n first_group amplitudes WITHOUT replacement
    # 2. Select n second_group amplitudes WITHOUT replacement
    # 3. Calculate first mean
    # 4. Calculate second mean
    # 5. Calculate difference
    # 6. Check whether first mean > second mean
    # 7. Store the result of this round in BootstrapResult object then in a list of BootstrapResult objects
    # 8. transform the mutable list to immutable tuple once the rounds finish
    _validate_amplitudes(first_amplitudes, first_group_name)
    _validate_amplitudes(second_amplitudes, second_group_name)
    n_samples=min(len(first_amplitudes), len(second_amplitudes))
    rng = np.random.default_rng(seed)
    # decide later where to put this
    if resampling_method=="without_replacement":
        replace_decision=False
    else:
        replace_decision=True
    bootstrap_rounds_results=[]
    for round_number in range(1,iterations+1):
        n_first_amplitudes=rng.choice(first_amplitudes, size=n_samples, replace=replace_decision)
        n_second_amplitudes=rng.choice(second_amplitudes, size=n_samples, replace=replace_decision)
        first_mean=np.mean(n_first_amplitudes)
        second_mean=np.mean(n_second_amplitudes)
        difference=first_mean-second_mean
        first_exceeds_second=True if difference>0 else False
        bootstrap_rounds_results.append(BootstrapRoundResult(round_number=round_number,first_mean=float(first_mean),second_mean=float(second_mean),difference=float(difference),first_exceeds_second=first_exceeds_second))
    bootstrap_rounds_results=tuple(bootstrap_rounds_results)
    return BootstrapResult(rounds=bootstrap_rounds_results,iterations=iterations,seed=seed,sample_count_per_group=n_samples,resampling_method=str(resampling_method))
def evaluate_bootstrap(
    bootstrap_result: BootstrapResult):
    freq = sum([1 for round_result in bootstrap_result.rounds if round_result.first_exceeds_second])
    if not len(bootstrap_result.rounds):
        raise ValueError("Bootstrap result contains no rounds.")
    rate = freq / len(bootstrap_result.rounds)
    return rate
