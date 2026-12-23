# Re-enabling the reaction-time checks

The reaction-time checks have code and tests but are not connected. The EOG regression and blink code
was removed; its logic is in [EOG_AND_BLINK_LOGIC.md](../EOG_AND_BLINK_LOGIC.md).
The last commit with the reaction-time integration is `463c827^`:

```bash
git show 463c827^:imprint/src/imprint/analysis/recognition.py
git show 463c827^:imprint/src/imprint/analysis/pipeline.py
```

Copy only the parts you need. **Do not check out the old files whole**: that would undo the later
participant-report and Irrelevance check fixes, and bring back the replaced
`_create_participant_rng` method (use `participant_rng`).

Test paths below are under `imprint/tests/`. Skipped tests carry a `skip` mark with a reason.

## Reaction-time checks (10 skipped tests)

Code:

1. `analysis/recognition.py`: accept `reaction_time_extraction` and `participant_id`, run the functions in
   `analysis/reaction_time.py`, require a matching participant ID, and include their results.
2. Combine their detections with the Irrelevance flag, honoring `countermeasure.deception_flag_on_detection`.
3. `analysis/pipeline.py` never passed reaction-time events, even in `463c827^`. Using them from the
   pipeline is new work.

Tests:

- Remove the module-level `pytestmark` in `test_reaction_time_integration.py`.
- Remove the skip from `test_initial_difference_requires_caller_identity_when_integrated_with_p300` in
  `test_reaction_time.py`, and make it go through `calculate_recognition_decision()`: the standalone
  function does not require an ID.

Before relying on results: the protocol owner must approve the trial, correctness, threshold and
missing-data rules.

## After restoring the checks

Run the tests from `imprint/` with `pipenv run pytest -q`, then update the [Imprint README](../../README.md),
[TASK_AUDIT.md](../progress/TASK_AUDIT.md) and [PROJECT_PROGRESS.md](../progress/PROJECT_PROGRESS.md),
and add a row to [CHANGELOG.md](../progress/CHANGELOG.md).
