# Re-enabling the switched-off checks

Three features have code and tests but are not connected. Each can be restored separately.
The last commit with the blink and reaction-time integration is `463c827^`:

```bash
git show 463c827^:imprint/src/imprint/analysis/recognition.py
git show 463c827^:imprint/src/imprint/analysis/pipeline.py
```

Copy only the parts you need. **Do not check out the old files whole**: that would undo the later
participant-report and Irrelevance check fixes, and bring back the replaced
`_create_participant_rng` method (use `participant_rng`).

Test paths below are under `imprint/tests/`. Skipped tests carry a `skip` mark with a reason.

## EOG regression (2 skipped tests)

Code, in `analysis/pipeline.py`:

1. `apply_eog_regression()` is ready to use, but nothing calls it.
2. In `preprocess()`, call it to correct the recording before filtering.
3. Pass `calibration_recording` through from `measure()` and `analyze()`.
4. Set `eog_regression_applied=calibration_recording is not None` in the result.

Tests:

- Remove the skip from the two `test_eog_regression_*` tests in `test_pipeline.py`.
- `test_analyze_end_to_end` expects `eog_regression_applied is None`; change it to `False`.
- `test_generate_participant_report` expects `eog_regression_applied` to be `None`; change it to `False`.

Before relying on results: validate on real EEG/EOG. Regression can remove brain activity that is correlated with eye signals.

## Blink detection and countermeasure (10 skipped tests)

Code:

1. `analysis/recognition.py`: accept `blink_ratio_result`, run `evaluate_blink_countermeasure()` before
   the P300 decision, and set `blink_countermeasure_result` on every returned result.
2. `analysis/pipeline.py`: `run_blink_detection()` is ready to use; call it from `analyze()`; import
   `evaluate_blink_countermeasure` and `BlinkCountermeasureStatus`; pass the blink result through
   `run_recognition()`; restore its handling in the early inconclusive branch of `analyze()`;
   set `blink_ratio_result` in the result.

Tests:

- Remove the skips from the blink tests in `test_blink_countermeasure.py`, `test_pipeline.py`
  (including the `missing_montage` case) and `test_participant_report.py`.
- Pass `blink_ratio_result` again in the `run_recognition()` calls in `test_pipeline.py`, and in the
  two `calculate_recognition_decision()` calls in `test_deception_checks.py` (restore its `_blink_result()` helper).
- In `test_recognition_positive` and `test_analyze_end_to_end`, replace the assertions that blink results are `None`.

Before relying on results: confirm the EOG montage (synthetic recordings name `EYE_VERTICAL` themselves);
get protocol approval for `fisher_significance_level`, `fisher_test_alternative` and the minimum of ten eligible trials.

## Reaction-time checks (10 skipped tests)

Code:

1. `analysis/recognition.py`: accept `reaction_time_extraction` and `participant_id`, run the functions in
   `analysis/reaction_time.py`, require a matching participant ID, and include their results.
2. Combine their detections with the Irrelevance flag, honoring `countermeasure.deception_flag_on_detection`.
3. `analysis/pipeline.py` never passed reaction-time events, even in `463c827^`. Using them from the
   pipeline is new work.

Tests:

- Remove the module-level `pytestmark` in `test_reaction_time_integration.py`.
- That file passes `blink_ratio_result`. If blink checks are still off, remove that argument and the `_blink_result()` helper.
- Remove the skip from `test_initial_difference_requires_caller_identity_when_integrated_with_p300` in
  `test_reaction_time.py`, and make it go through `calculate_recognition_decision()`: the standalone
  function does not require an ID.

Before relying on results: the protocol owner must approve the trial, correctness, threshold and
missing-data rules.

## After restoring a feature

Run the tests from `imprint/` with `pipenv run pytest -q`, then update the [Imprint README](../../README.md),
[TASK_AUDIT.md](../progress/TASK_AUDIT.md) and [PROJECT_PROGRESS.md](../progress/PROJECT_PROGRESS.md),
and add a row to [CHANGELOG.md](../progress/CHANGELOG.md).
