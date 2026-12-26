# Imprint project progress

**Scope:** the current state of Imprint only, not the older research code at the repository root. If this document and the code disagree, the code is right.

**Last updated:** 2026-12-24

| Looking for | Go to |
|---|---|
| What each module and API does | [API_REFERENCE.md](../API_REFERENCE.md) |
| Status of the 38 tasks | [TASK_AUDIT.md](TASK_AUDIT.md) |
| What changed and when, and past test runs | [CHANGELOG.md](CHANGELOG.md) |
| Turning the reaction-time checks back on | [reenabling-checks.md](../guides/reenabling-checks.md) |
| Installing and configuring | [Imprint README](../../README.md) |

## Current status

Imprint is a Python package for a P300 Concealed Information Test (CIT). It takes a continuous EEG recording, measures P300 responses, decides whether the participant recognises the Probe item, and compares decisions with separately stored participant conditions.

| Area | State |
|---|---|
| Synthetic EEG, P300 and event schedules | Working; the signal model is provisional |
| Filtering, epoching, artifact rejection, baseline, P300 measurement | Working in the pipeline |
| Recognition: Probe count, quality, attention, Irrelevance and main bootstrap checks | Working in the pipeline |
| Participant JSON report and study evaluation | Working |
| Reaction-time checks | Switched off: the code is commented out and its tests were deleted |
| Blink check | Working in the pipeline; see [EOG_AND_BLINK_LOGIC.md](../EOG_AND_BLINK_LOGIC.md) |
| EOG regression | Working in the pipeline when a calibration recording is given. The simulator can make one, but the notebooks do not use it yet |
| ERP Core P3 source adapter | Written and tested; the raw dataset is not in the project |
| Blink simulation | Ordinary blinks, sideways eye movements and the extra Probe blinks of deliberate blinkers work. The blink check catches most of the deliberate blinkers. The calibration recording works |
| Demo page | Working: a Python program serves the page, which plays a stored session; see the [README](../../README.md#start-the-demo). The result screen is not built |
| Demo sessions | Working: one command creates the five demo people as EDF+ files, with the true answers in a separate file; see the [README](../../README.md#create-the-demo-sessions) |
| Command line for the analysis, hardware input, learned recording quality | Not started |

**Latest test run (2026-12-26):** 522 passed, 0 skipped, 0 failed. The reaction-time checks and the ERP Core reaction-time parser have no tests.

**Results so far are synthetic only.** The full system, with simulated blinks and calibration, reached 94.79% accuracy over 1,133 conclusive Knows / Does-not-know participants, with 67 inconclusive (2026-12-23). Single groups of 300 ranged from 91% to 97%. It does not show how Imprint performs on real EEG. The figures, and why they are higher than the earlier 85.29%, are in [DEMO_PLAN.md](DEMO_PLAN.md#accuracy-results).

## How data flows

```mermaid
flowchart LR
  T[configs/default.toml] --> C[Validated ImprintConfig]
  P[Participant conditions] --> E[Evaluation: response profile]
  C --> Sch[Event schedule]
  Sch --> S[SyntheticDataSource]
  E -->|numbers only, no condition| S
  S --> R[Recording]
  R --> F[Filter] --> Ep[Epoch] --> Art[Reject artifacts] --> B[Baseline] --> M[Measure P300]
  M --> D[Group by stimulus] --> Rec[Recognition decision]
  Rec --> Rep[Participant report]
  Rec --> St[Study evaluation]
  P --> St
```

- The schedule is created first, and the recording length is calculated from it. Calls without events use `[synthetic].duration_s`.
- The participant's condition stays in the evaluation layer. Only numeric amplitudes reach the signal generator.
- Study evaluation joins results to conditions by participant ID, after analysis is finished.

## Design rules

| Rule | Why and what it means |
|---|---|
| Signals are in volts, shaped `(channels, samples)`. | Every source and processing step shares the `Recording` contract. |
| New sources implement `DataSource._load()` and return a `Recording`. | The analysis code then works with any source. |
| Settings come only from `ImprintConfig`. | Pass the loaded config in; do not read configuration files or define defaults elsewhere. |
| Participant conditions live only in `evaluation/`. | Condition words are rejected in IDs, channel names and metadata. The check cannot recognise codes or aliases that do not contain a known condition word. |
| Schedules accept a participant ID, never a `Participant` object. | This keeps the condition out of event records. |
| The `Recording` array is read-only but not copied. | Do not change the original array after handing it over. |
| Synthetic P300 is off unless a response profile is given. | It is a controlled test signal, not validated physiology. |
| `EYE_HORIZONTAL` and `EYE_VERTICAL` are placeholder names. | The physical eye channels have not been decided. |

**To add a setting,** update `configs/default.toml`, its dataclass in `config/settings.py`, the parser in `config/loader.py`, the tests and the code that uses it. Say in the TOML comment whether the value is approved, provisional or unresolved.

## Known limitations

**Scientific**
- Nothing has been validated on real Imprint recordings.
- The P300 shape, amplitudes, timing and channel gains are assumptions. There is no model of spatial covariance, channel coupling or differences between participants, except in how often they blink. The size, timing and spread of blinks and eye movements are provisional.
- The pipeline is told whether recording quality is acceptable; it does not work it out.
- The blink check and EOG regression are untested on real Imprint recordings, and all `[blink_check]` settings are provisional. The physical eye channels, their polarity and blink labels are unknown.
- Regression can remove real brain activity that resembles the eye signal.
- Reaction-time rules are proposals awaiting approval from the protocol owner.

**Software**
- These settings are loaded but no code outside `config/` uses them:
  - `[signal]`: `eye_device_inputs`
  - `[bootstrap]`: `comparison_groups`, `equalize_samples`
  - `[countermeasure]`: `irrelevance_comparison_threshold`, `compare_against_remaining_irrelevance`, `deception_flag_on_detection`
  - `[reproducibility]`: `capture_effective_config`, `capture_code_revision`, `capture_software_versions`, `capture_source_identity`
  - `[evaluation]`: `keep_proxy_labels_explicit`
  - `[reporting]`: `output_directory`, `format`
- The 600- and 800-participant notebooks will regenerate their cached recordings on the next run, because removing `total_channel_count` changed the cache fingerprint and the countermeasure change raised their simulation version. Their saved results predate both changes and the lower drift noise. The 800-participant notebook uses the default sampling method, which is now `with_replacement`; its saved results used `without_replacement`.
- The repository's main `README.md` names `default.yaml`; the real file is `configs/default.toml`.

## Next work

**First:** the examiner demo (eye signals, EDF+ files, a demo screen, PostgreSQL and LDA). See [DEMO_PLAN.md](DEMO_PLAN.md) for its decisions and open questions.

The rest is not in priority order. Task numbers refer to [TASK_AUDIT.md](TASK_AUDIT.md).

| Work | What it needs |
|---|---|
| Decide whether to reconnect the reaction-time checks | [reenabling-checks.md](../guides/reenabling-checks.md) |
| Validate blink ratios (Task 23) | EOG montage, reference and polarity; blind-labelled Imprint recordings; one rule for Probe and Irrelevance |
| Approve the reaction-time rules (Task 25) | Trial choice, correctness, thresholds, missing data and the effect on the decision; then real response data |
| Get supervisor approval for the blink settings, and tell Jasmine about the 1-second blink check | Next; see the steps in [DEMO_PLAN.md](DEMO_PLAN.md#eye-signal-steps) |
| Approve the blink check settings (Task 24) | Protocol approval of the values in `[blink_check]` |
| Finish checking the ERP Core adapter (Task 30) | A repeatable load check with the real dataset |
| Add recording-quality assessment (Task 30) | Blind quality labels and a model validated by participant. Do not train it on conditions or recognition results |
| Extend artifact-rejection tests (Task 35) | Exact-threshold and channel-selection cases |
| Finish provenance (Task 34) and the command line (Task 36) | Save the config and code version with analysis results |
| Define the 48-level signal, noise and repetition study | Keep it separate from the five participant conditions |

## Development environment

- Python 3.11 or newer. Imprint's own dependencies are NumPy, SciPy, MNE, edfio, FastAPI and uvicorn, plus pytest and httpx for testing (`pyproject.toml`).
- The `Pipfile` at the repository root sets up the shared environment and is the only supported way to install the Python packages. Commands are in [AGENTS.md](../../AGENTS.md).
