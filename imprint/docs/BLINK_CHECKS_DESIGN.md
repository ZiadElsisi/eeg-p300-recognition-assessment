# Design: simulated blinks, EOG regression and the blink check

**Status:** draft, waiting for approval. Nothing below is built yet.
**Date:** 2026-12-23

## Why

The audience is the graduation examiners, and the exam is close. They should see a session where a person hides recognition by blinking, see Imprint catch it, and get numbers showing what each step does.

The EOG regression and blink detection code exists, but `analyze()` does not use it, and simulated recordings contain no blinks to test it on.

## Goals

1. Simulated sessions contain natural blinks, and deliberate blinkers blink on Probe pictures.
2. `analyze()` corrects blinks with EOG regression and includes the blink check in the decision.
3. A before/after comparison shows the effect of each step.

**Not in this work:** the screen and EDF+ (next), PostgreSQL, LDA, reaction-time checks, real recordings.

**What would make it a failure:** claiming that regression improves accuracy without evidence, passing a participant's condition to the analysis, or adding files with no clear purpose.

## Approaches

| Approach | Gain | Cost |
|---|---|---|
| **A. Merge `refactor/blink`, then build on it (chosen by Ziad)** | One version of the blink code; Jasmine's work is kept | Conflicts to resolve |
| B. Switch the older code on `main` back on | Nothing to merge | Two versions, or a harder merge later |

A was chosen for a single version of the code. The merge is done on the local branch `feature/blink-integration`: 508 tests passed, 22 skipped, and reports for 15 simulated people did not change.

## How it will work

**1. Simulated blinks.** One new file, `data/synthetic/blinks.py`, next to `p300_generation.py` and built the same way.
- A blink is a smooth bump of about 0.4 s. It is largest on `EYE_VERTICAL` and spreads to the brain channels, most at Fz and least at the back of the head.
- Everyone blinks naturally, about 15 times a minute. Deliberate Probe blinkers also blink on about 60% of Probe pictures.
- Settings go in a new `[synthetic_blinks]` section, marked provisional.
- `evaluation/synthetic_generation.py` turns the condition into numbers, as it does for P300. The generator never sees the condition.
- Blinks get their own random stream, so the background, schedule and P300 stay the same for a given seed.

**2. Calibration.** The regression must learn from a separate recording of the same session.
- Each simulated session gets a 60-second calibration recording without pictures: deliberate blinks and side-to-side eye movements.
- Both recordings carry the same `session_id`. The calibration uses its own random stream, so its background differs from the session's.
- `evaluation/synthetic_generation.py` gets a function that returns calibration recordings. `generate_recordings_for_cohort` keeps its current return value.

**3. Analysis.** `analyze()` will run in this order:
1. Detect blinks on the original recording.
2. If a calibration recording is given, correct the brain channels.
3. Filter, epoch, reject artifacts, correct the baseline and measure P300, as now.
4. Run all checks, now including the blink check. The report shows every result.
5. Decide.

| Blink check result | Decision |
|---|---|
| Probe blink share is more than 0.10 above Irrelevance, and Fisher's test is significant | `INCONCLUSIVE` |
| Not triggered | The usual checks and bootstrap decide |
| Too few usable trials, or settings missing | No decision, with the reason (the earlier rule) |

## Evidence

The same simulated people are analysed three ways: without blinks, with blinks uncorrected, and with blinks corrected. The comparison uses 100 people for each of the five conditions, in one notebook, `notebooks/Imprint_Blink_Comparison.ipynb`. It reports decisions, blink check results, rejected trials and the error in the measured P300.

**First estimate** (throwaway code, 20 people per row; not a project result):

| | Blink check triggered | Trials rejected per person, uncorrected | Corrected | Decisions changed by correction |
|---|---|---|---|---|
| Knowing | 0 of 20 | 1.45 | 0 | none visible |
| Innocent | 0 of 20 | 1.35 | 0 | none visible |
| Deliberate Probe blinker | 20 of 20 | 2.0 | 0 | none visible |

So the blink check looks useful, while regression only saves a few trials and did not change the decision totals. The project should say that, unless the full comparison shows otherwise.

The estimate also showed why calibration needs side-to-side eye movements. Without them, the regression linked the horizontal eye channel to the brain channels with a false slope of up to 0.49; with them, 0.08.

## Limits to state openly

- The blink shape, size, spread and rates are assumptions. A simulation with chosen blinks cannot prove how well detection works on real people.
- Simulated P300 never reaches the eye channels, so this cannot show how much real brain activity regression might remove.
- The Fisher settings (0.05, `greater`, at least ten trials) and the 100 µV blink threshold are provisional and need the supervisor's approval.

## Tests

- Unskip the 10 blink and 2 EOG tests, following `guides/reenabling-checks.md`.
- Without a blink profile, a recording's signal is identical to today's.
- The same seed gives the same blinks, and no condition appears in recordings or reports.
- A deliberate Probe blinker is `INCONCLUSIVE`; a natural blinker does not trigger the check.
- Regression brings the brain channels closer to the same recording without blinks.

## Left to the builder

- Exact names, the bump formula and the per-channel spread values (each marked provisional).
- Raising the generator version so old cached recordings are not reused. The 600- and 800-person notebooks are not rerun as part of this work.
- Updating the documents listed in `AGENTS.md`. When the work is finished, this file is removed and its lasting parts move into `API_REFERENCE.md` and `PROJECT_PROGRESS.md`.

## Before anything reaches `main`

- Jasmine confirms that `refactor/blink` is finished.
- Ziad decides what to do with the unsaved edits in `data/synthetic/`, which overlap this branch.
