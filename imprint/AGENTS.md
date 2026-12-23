# AI Development Protocol

These instructions apply to every AI coding agent working in this repository, regardless of tool. **Imprint (`imprint/`) is the main project.** Its progress record does not cover the legacy research workflow at the repository root.

Paths in this file are relative to `imprint/` unless it says otherwise.

## Where documents go

Keep documents in `docs/` and list each one in `docs/README.md`: how-to guides in `docs/guides/`, status documents in `docs/progress/`. Do not add documents or agent instruction files at the repository root.

## Before implementation

1. Read this file and `docs/progress/PROJECT_PROGRESS.md`.
2. Read `README.md` and the relevant source, tests, configuration, and package metadata.
3. Confirm whether the requested behavior already exists and identify reusable contracts and functions.
4. Treat source code as the authority for current behavior. Distinguish approved decisions, provisional defaults, inferences, and unknowns.
5. Preserve the Imprint package boundaries and inject the validated `ImprintConfig` rather than adding independent configuration reads or defaults.
6. Before creating or updating an Imprint review, read `reviews/README.md`. Save the finished review as a PDF in the ignored `reviews/` folder, include the responsible person's exact name on the opening page, and ask the user if that name is not available or unambiguous.

## Commands

Set up once (Pipenv finds the `Pipfile` at the repository root):

```bash
pipenv sync --dev
```

Imprint tests:

```bash
pipenv run pytest -q
```

Root research-code tests (run from the repository root; every run rewrites `reports/unit_test_report.md` there):

```bash
pipenv run pytest -q tests
```

Whitespace check before committing:

```bash
git diff --check
```

No linter or type checker is installed or required yet. `pyrightconfig.json` holds settings for editors; do not report a lint or type check as run.

Some tests are skipped because features are switched off. Before turning one back on, read `docs/guides/reenabling-checks.md`.

## Commits

Never add yourself, or any AI tool, as the author or co-author of a commit. Do not write a `Co-Authored-By` line for an AI agent, even if your tool adds one by default. The person you are working for is the only author.

## Participant data

Never commit participant data, whether real or synthetic. This includes cohort or condition-assignment files, EEG recordings (`.npz`, `.fif`, `.mat`, `.edf`, `.set`, `.fdt`), per-participant reports, run records and `pipeline_runs/` output. In `notebooks/data/`, commit only `.gitignore`.

`.gitignore` does not catch every case (for example, a cohort JSON written directly into `notebooks/data/`), so check `git status` before staging and add files by name.

## During implementation

- Reuse existing APIs where appropriate; avoid duplicate behavior and unnecessary abstractions.
- Do not silently change public interfaces or established architecture. Record material decisions and compatibility effects.
- Keep participant-condition truth separate from recordings, stimulus events, and participant-analysis inputs.
- Keep signal data in volts and use the shared `(channels, samples)` `Recording` contract.
- Do not modify unrelated repository-root/legacy workflow files as part of an Imprint task.
- Do not document planned behavior as implemented. Mark unverified details explicitly.

## Verify and update memory

After a meaningful implementation:

1. Review the changed files and run relevant existing Imprint tests and checks when requested or appropriate to the task.
2. Report checks that were run, their actual results, and any checks that could not be run. Never infer a passing result.
3. Update the documents in the same task, keeping each fact in one place:
   - `docs/progress/CHANGELOG.md`: add a dated row to the top of the table, with the checks that were run.
   - `docs/progress/PROJECT_PROGRESS.md`: update the current status, design rules, limitations and next work. Replace outdated text instead of adding to it, and put no history here.
   - `docs/API_REFERENCE.md`: update it when a module or API changes.
   - `docs/progress/TASK_AUDIT.md`: update it when a task's status changes.
4. Keep the memory scoped to Imprint; do not imply it describes the separate legacy workflow.

## Final task report

Report what changed, the files and interfaces affected, existing components reused, verification results, remaining issues, and which documents in `docs/` were updated. If one needed updating and could not be, say why.
