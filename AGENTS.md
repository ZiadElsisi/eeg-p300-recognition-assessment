# AI Development Protocol

These instructions apply to every AI coding agent working in this repository, regardless of tool. The maintained implementation memory in this repository is scoped to the **Imprint sub-project** under `imprint/`; it is not an audit of the legacy research workflow at the repository root.

## Before implementation

1. Read this file and `PROJECT_PROGRESS.md`.
2. Read `imprint/README.md` and the relevant source, tests, configuration, and package metadata.
3. Confirm whether the requested behavior already exists and identify reusable contracts and functions.
4. Treat source code as the authority for current behavior. Distinguish approved decisions, provisional defaults, inferences, and unknowns.
5. Preserve the Imprint package boundaries and inject the validated `ImprintConfig` rather than adding independent configuration reads or defaults.
6. Before creating or updating an Imprint review, read `imprint/reviews/README.md`. Save the finished review as a PDF in the ignored `imprint/reviews/` folder, include the responsible person's exact name on the opening page, and ask the user if that name is not available or unambiguous.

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
3. Update `PROJECT_PROGRESS.md` in the same task. Synchronize affected architecture, module/API inventory, configuration, status, limitations, next tasks, tests, and history sections. Add a dated change-history entry and avoid duplicated entries.
4. Keep the memory scoped to Imprint; do not imply it describes the separate legacy workflow.

## Final task report

Report what changed, the files and interfaces affected, existing components reused, verification results, remaining issues, and whether `PROJECT_PROGRESS.md` was updated. If it could not be updated, say why.
