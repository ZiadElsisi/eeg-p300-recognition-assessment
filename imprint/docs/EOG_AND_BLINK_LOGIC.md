# EOG and blink logic

This is the full logic of the EOG regression, blink detection and blink check as it was before the code was removed. Use it as the specification for the rebuild. **None of this is in the code now.** The new structure is under [Design for the rebuild](#design-for-the-rebuild).

The code itself stays in Git history: Jasmine's branch `refactor/blink` (commit `41fafde`, on GitHub) and the merge commit `5ebe69c`. The link from the blink check to the decision was removed earlier, on 2026-12-11; its last version is in `463c827^`.

## The idea

Blinking causes two separate problems, so there are two separate parts:

| Problem | Part | Result |
|---|---|---|
| A blink leaks into the brain channels and distorts the P300 | **EOG regression** | A corrected recording |
| A person may blink on purpose at Probe pictures to hide recognition | **Blink detection**, then the **blink check** | A reason to call the result inconclusive |

EOG is the electrical signal of the eyes, recorded by the two eye channels.

```text
                     ┌─> EOG regression ─> filter ─> epochs ─> P300 ─> bootstrap ─┐
original recording ──┤                                                            ├─> decision
                     └─> blink detection ─> blink check ──────────────────────────┘
```

Detection reads the **original** recording. Regression changes only the brain channels, so an eye-only signal could also be read afterwards, but a signal that uses a brain channel as its reference could not.

## 1. EOG regression

**Input:** a calibration recording and the session recording. **Output:** a new recording with corrected brain channels. Eye channels, events and metadata do not change.

**Learn from the calibration recording:**
1. Take the eye channels as predictors and each brain channel as the value to predict.
2. Subtract each channel's calibration mean.
3. Fit ordinary least squares. This gives one slope per eye channel and brain channel, in volts per volt.

**Correct the session recording:**

```text
corrected brain = brain − (eye − calibration eye mean) × slopes
```

**Rules:**
- Calibration and session must have the same participant, session, channels and sampling rate. If both recordings have a `session_id`, the IDs must match. Otherwise both must have the same `recording_id`.
- The calibration recording cannot be corrected with its own slopes unless the caller allows it. It is recognised by its recording ID, shared memory or identical content.
- Fitting stops with an error if there are no eye or brain channels, an eye channel is constant, there are too few samples (at most the number of eye channels plus one), values are not finite, or the eye channels are too similar to separate.
- Without a calibration recording, the session is returned unchanged and the result records that no regression was applied.
- It ran first, before filtering.

**Numerical details worth keeping:** centre on the first sample before taking the mean, so a large constant offset does not hide small changes; divide each eye channel by its largest value before fitting; treat the fit as unsafe below a relative cutoff of max(√ε, ε × samples), where ε is float64 precision.

**Known risk:** regression removes anything related to the eye signal, including real brain activity.

## 2. Blink detection

**Input:** the original recording. **Output:** blink, no blink or unusable for each picture, then a blink share per category.

**Choose the eye signal:** one eye channel, or the first channel minus the second. The first must be an eye channel; the second may be an eye or brain channel. The names come from the settings or, if unset, from the recording's own metadata:

| Source | Eye signal |
|---|---|
| Synthetic | `EYE_VERTICAL` |
| ERP CORE | `VEOG_lower` − `FP2` |

**Classify each picture:**
1. Take the signal while the picture is shown: 0 to 300 ms. For ERP CORE, use each stimulus's own recorded duration (200 ms).
2. Slide a 100 ms window across it in 25 ms steps, always including a final window that ends at the last sample.
3. In each window, take the highest value minus the lowest, in microvolts.
4. It is a **blink** if the largest result is strictly above 100 µV.
5. It is **unusable**, not "no blink", if the picture runs past the edge of the recording or the signal is missing or not finite.

**Summarise Probe, Irrelevance and Target separately:**

```text
blink share = blinks ÷ (blinks + no blinks)      unusable pictures are not counted
difference  = Probe share − Irrelevance share    keeps its sign
```

A category with no usable pictures has no share. If the recording had no events, no eye channel or eye use was off, the pipeline marked every picture unusable instead of stopping.

## 3. Blink check

**Input:** the blink summary. Target is not used.

| Step | Condition | Status |
|---|---|---|
| 1 | The comparison or the Fisher test is switched off | `CONFIGURATION_UNRESOLVED` |
| 2 | Probe or Irrelevance has fewer than 10 usable pictures, or the numbers are missing or disagree | `INSUFFICIENT_DATA` |
| 3 | Difference is 0.10 or less | `NOT_TRIGGERED` |
| 4 | Significance level or direction is not set | `CONFIGURATION_UNRESOLVED` |
| 5 | Fisher p-value is 0.05 or more | `NOT_TRIGGERED` |
| 6 | Difference is above 0.10 **and** p is below 0.05 | `INCONCLUSIVE` |

Fisher's exact test uses this table, with direction `greater` (Probe has more blinks):

| | Blink | No blink |
|---|---|---|
| Probe | a | b |
| Irrelevance | c | d |

## 4. Effect on the decision

This is the rule as last connected in `463c827^`:

| Blink check | Decision |
|---|---|
| `INCONCLUSIVE` | Inconclusive; the attention, Irrelevance and P300 checks are not run |
| `NOT_TRIGGERED` | The other checks and the bootstrap decide |
| `INSUFFICIENT_DATA` or `CONFIGURATION_UNRESOLVED` | No decision (`None`), with the reason |

The blink check did not set the "investigation required" flag. The participant report included the blink summary, the blink check and whether regression was applied.

## Settings

All were in `[blink_correction]`. None is approved by the protocol owner.

| Setting | Value | Used for |
|---|---|---|
| `use_eye_channels` | `true` | Turns regression and detection on |
| `eog_blink_channel_names` | unset | Overrides the recording's own eye signal |
| `eog_blink_peak_to_peak_threshold_uv` | 100 | Blink limit, µV |
| `eog_blink_window_duration_ms` | 100 | Window length; must fit within the picture time |
| `eog_blink_window_step_ms` | 25 | Window step; must not exceed the window length |
| `blink_ratio_difference_threshold` | 0.10 | Smallest difference that matters |
| `compare_probe_irrelevance`, `require_significant_fisher_test` | `true` | Both had to be true for the check to run |
| `fisher_significance_level` | 0.05 | p-value limit |
| `fisher_test_alternative` | `greater` | Test direction |
| `method` | `regression` | Nothing |
| `remove_category_average_response` | `true` | Only the unused averaging step below |

The minimum of 10 usable pictures was fixed in the code, not in the settings.

## What made the old code hard to follow

- The logic was spread over four modules, plus the pipeline, result, report, config and data source files.
- Detection had two versions, one for Imprint and one for ERP CORE, with separate result types.
- The eye channel was chosen and checked in both the pipeline and the detector.
- A step that subtracted each category's average eye signal (`adjust_blink_activity`, `adjust_event_locked_eog`) was never used by detection or the decision.
- Two switches could only make the check refuse to run, and `method` did nothing.
- The blink check rechecked every count that detection had just calculated.

## What we know from testing

- Simulated recordings have never contained blinks. Detection found 0 in 480 pictures in one session, so it has only been tested on small made-up signals.
- On ERP CORE participant `sub-001`, Jasmine recorded 21 of 200 pictures as blinks (2026-12-14). The dataset has no blink labels, so this is not an accuracy figure.
- In a throwaway estimate (20 simulated people per group, with added blinks), the check caught 20 of 20 deliberate Probe blinkers and no natural blinkers. Regression saved about 1 to 2 rejected trials per person but did not change the decision totals.
- In that estimate, calibration with blinks alone gave false slopes of up to 0.49 for the horizontal eye channel. Adding side-to-side eye movements reduced this to 0.08.

# Design for the rebuild

**Status:** draft from 2026-12-23, waiting for Ziad's approval. The sections above describe the old code; this one describes the new code.

**Goal:** the same logic, in a structure that can be read quickly and explained to the examiners.

**It has failed if** EOG or blink code spreads through the project again, or if it gives different answers from the old rules in a way not listed below.

## Approaches

| Approach | Good | Bad |
|---|---|---|
| **A. One file per job (chosen by Ziad)** | Each file answers one question | Two files to know about |
| B. One file for everything | Only one place to look | Mixes signal cleaning with the decision |

## The two files

| File | Main function | Returns |
|---|---|---|
| `processing/eog_regression.py` | `remove_eye_signal(recording, calibration)` | A corrected `Recording` |
| `analysis/blink_check.py` | `check_blinks(recording, config)` | One `CheckResult`, like the attention and quality checks |

`check_blinks` reads from top to bottom in three steps: get the eye signal for each picture, mark each picture as blink, no blink or unusable, then compare Probe with Irrelevance.

`CheckResult` already exists, and so do the statuses it needs, so there are no new result types:

| Result | Status | Decision (same as before) |
|---|---|---|
| No suspicious blinking | `PASSED` | The other checks and the bootstrap decide |
| Too many blinks on Probe | `DETECTED` | Inconclusive; the other checks are not run |
| Not enough usable pictures, or no eye channel | `INSUFFICIENT_DATA` | No decision, with the reason |

The measured value is the Probe share minus the Irrelevance share. The reason text gives the counts and the p-value, for example: "Blinks on 48 of 80 Probe and 34 of 320 Irrelevance pictures, p < 0.001."

## In the pipeline

```text
analyze(recording, participant_id, recording_quality, calibration_recording=None)

  blink_check = check_blinks(recording, config)                     original recording
  if a calibration recording is given:
      recording = remove_eye_signal(recording, calibration_recording)
  filter → epochs → artifact rejection → baseline → P300            as now
  decision(..., blink_check)
```

## What else changes

| Place | Change |
|---|---|
| `analysis/pipeline.py` | The two calls above |
| `analysis/recognition.py` | Receives `blink_check` and applies the decision table above |
| `analysis/results.py`, `reporting/participant.py` | One field: whether the eye signal was removed. The blink check appears in the report with the other checks |
| `config/`, `default.toml` | One section, `[blink_check]` |
| `tests/` | One test file for each new file, plus cases in the existing pipeline tests |

Data sources, the generator and `evaluation/` do not change.

```toml
[blink_check]                       # all provisional, not approved by the protocol owner
channels = ["EYE_VERTICAL"]         # one channel, or two for first minus second
blink_threshold_uv = 100.0
window_ms = 100.0
window_step_ms = 25.0
minimum_trials = 10
share_difference_threshold = 0.10
significance_level = 0.05
```

Regression needs no settings: it runs when a calibration recording is given.

## Differences from the old code

| Old | New | Why |
|---|---|---|
| Eye channel named by each data source, with an override in the settings | Named only in the settings. ERP CORE needs `["VEOG_lower", "FP2"]` | One place to look |
| A separate version for ERP CORE's own stimulus labels | Removed | Not part of the Concealed Information Test |
| Average-subtraction step, `method` and three on/off switches | Removed | Unused, or only able to stop the check from running |
| Fisher direction and minimum trials | Direction fixed as "Probe has more"; the minimum becomes a setting | The question only goes one way |
| A calibration recording could be matched by `recording_id`, or corrected with itself on request | Both recordings need the same `session_id`, and it can never be corrected with itself | One clear rule |
| Result stored for every picture | Only the counts | Nothing used the individual results |

All other rules, formulas and numerical details stay as described above.

## How we will know it works

1. **Same answers as the old code:** the old version from commit `5ebe69c` and the new one get the same made-up signals. The slopes, corrected signals, blink counts and check results must match.
2. **Same decisions as today:** the 15 simulated people have no blinks, so their decisions must not change.
3. **The check matters:** a test recording with blinks added to most Probe pictures must be inconclusive, and one with the same blink share everywhere must pass.
4. The full Imprint test suite passes.

## Limits

- Simulated sessions still contain no blinks and no calibration recording after this work, so a full simulated session will not yet show either part doing anything. Adding both to the simulator is the next step, with its own short design.
- A recording without the configured eye channel gets no decision, as before.
- The settings are still provisional, and nothing has been tested on real Imprint recordings.

## Left to the builder

Names of the small helper functions, exact wording of the reasons, and the document updates listed in `AGENTS.md`. When the rebuild is finished, this document is shortened to describe only the new code.
