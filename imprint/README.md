# Imprint

Imprint is the P300 Concealed Information Test (CIT) sub-project in this repository. It uses the existing repository and Git history; it is not a duplicate of the legacy project or a nested Git repository.

## Project layout

```text
imprint/
├── configs/default.toml  Single default configuration source
├── src/imprint/
│   ├── config/           Typed settings and configuration loading
│   ├── core/             Shared Recording, event, and source contracts
│   ├── data/             Synthetic EEG and ERP Core development adapters
│   ├── processing/       Source-independent EEG processing
│   ├── analysis/         Participant-level measurements and decisions
│   ├── evaluation/       Study-level evaluation against separate labels
│   └── reporting/        Result and provenance output
├── tests/
└── pyproject.toml
```

These directories define ownership boundaries. Their presence does not mean that later scientific functionality is implemented.

## Install and test

Python 3.11 or newer is required. From this directory:

```sh
python -m pip install -e ".[test]"
python -m pytest
```

## Load and use configuration

`configs/default.toml` is the only default configuration file. Load it through the public API; application modules should receive the resulting object instead of independently reading TOML:

```python
from imprint.config import load_config

config = load_config()
sampling_rate = config.signal.sampling_rate
repetitions = config.session.repetitions_per_picture
epoch_start = config.epoching.epoch_start_seconds
bootstrap_iterations = config.bootstrap.iterations
```

`load_config(path=None, overrides=None)` accepts an optional TOML path and nested Python mapping overrides. For example, `load_config(overrides={"synthetic": {"duration_s": 2.0}})` makes a validated, isolated effective configuration. Save it for a run with `config.save_effective_config("results/effective.json")`; the serialized output includes derived trial totals and, when enabled in the TOML, supplied overrides.

The loader rejects missing or unknown sections and keys, malformed TOML, invalid individual values, and invalid relationships such as mismatched channel counts, baseline outside the epoch, filter cutoffs at or beyond Nyquist, and trial counts that cannot divide evenly among blocks.

Synthetic generation accepts a root `seed`; `SyntheticDataSource(..., seed=..., participant_id=...)` can override it per run. Named component and event streams are derived from stable stream IDs and a SHA-256 participant key, so repeating a participant/root-seed pair reproduces its output and generating participants in a different order does not change their data. `Recording.metadata` stores the root seed, RNG strategy/stream provenance, effective configuration JSON and digest, and the realized duration/sample count. The effective configuration records a source-level seed override.

`[synthetic].duration_s` (10 seconds by default) is used for standalone generation without a schedule. Full experiment generation calls `generate_synthetic_cohort(config, cohort)`; it creates each participant's complete event schedule first, then `SyntheticDataSource` calculates duration from the latest actual onset. Every event has a `stimulus_id` distinct from its per-occurrence `trial_id`; scheduled IDs repeat for the configured presentations of the same item, allowing per-stimulus analysis. Direct event construction without an explicit stimulus ID falls back to its trial ID. The 2–3 second intervals are onset-to-onset, so picture duration is not added between trials. Recording length is the later of the configured initial lead-in and the final event onset plus its required margin: at least the 300 ms picture duration, or the longer P300 support when P300 is enabled. The provisional Gaussian has explicit finite support through four width SDs after its peak; latency jitter is clipped to three configured SDs. Samples are allocated as `ceil(duration_s * sampling_rate)` and the realized duration is `n_samples / sampling_rate`. The approximate 20-minute session value does not constrain recording length.

Background EEG generation remains separate from the optional synthetic P300 component. To add event-locked P300 waveforms, pass a `P300ResponseProfile` to `SyntheticDataSource` with the event tuple. The evaluation-only `generate_synthetic_cohort(config, cohort, events_by_participant=None)` helper can generate the session schedule itself or accept a supplied schedule, maps each cohort condition to a numeric profile, then calls the source; it returns ordinary `Recording` objects without condition fields or labels. The generator itself sees only that profile and the stimulus events. Each `P300Measurement` and `P300Exclusion` retains the event's `stimulus_id`; analysis data preparation uses it to group repeated Irrelevance amplitudes by picture identity. The Gaussian waveform, amplitudes, channel gains, timing support, and condition mapping are provisional simulation assumptions, not validated physiology. Probe/Irrelevance/Target event responses are supported. Filtering, epoching, artifact rejection, baseline correction, P300 measurement, and standalone recognition checks are implemented. The reusable participant pipeline and study/report APIs are not. The separate 48-level background/noise/repetition grid and 800-person design shown in the study plan are also not implemented by this P300 task.

The current provisional condition mapping is:

| Evaluation condition | Synthetic response profile |
|---|---|
| Knowing | Probe amplitude exceeds Irrelevance; Target also receives a response. |
| Innocent | Probe and Irrelevance amplitudes match; Target receives a response. |
| Countermeasures | Knowing profile plus a seeded selection of configured Irrelevance trials elevated to a Probe-like amplitude. This is a simplified scenario, not a behavioral model. |
| Inattentive | Probe, Irrelevance, and Target amplitudes are scaled down, weakening the attention-check response. |
| Deliberate Probe Blinkers | Same neural response profile as Knowing; no blink artifact is generated. |

The default provisional model uses a 400 ms peak latency, 100 ms Gaussian width, 8 µV recognized/Target responses, 2 µV baseline responses, 0.5 µV trial amplitude standard deviation, and 0 ms latency jitter. Pz receives the largest configured gain, other brain channels receive smaller per-name gains, and eye channels receive none. These values exist to control reproducible test simulations; they are not claims about validated physiology.

## Configuration decisions

The TOML comments identify approved values, existing implementation defaults, inferred choices, and unresolved decisions. The approved experiment settings include six brain channels (`Fz`, `Cz`, `Pz`, `P3`, `P4`, `Oz`) plus two eye channels (eight acquisition channels total), 0.1–30 Hz filtering, −0.2 to 1.5 second epochs, a −0.2 to 0 second baseline, 150 µV peak-to-peak brain-channel rejection, Pz mean amplitude from 300–600 ms, Probe/Irrelevance comparison, a minimum of 10 Probe epochs, 1,000 bootstrap iterations, a 0.90 recognition threshold, and the 12-picture, 480-trial, four-block session design.

The existing synthetic generator values and the new `[synthetic_p300]` waveform/channel settings are labeled provisional; they are not presented as approved physiological parameters. `[p300]` configures analysis measurement, while `[synthetic_p300]` configures the generated event-related waveform. Bootstrap uses the selected `without_replacement` policy and preserves the original equal-count rule: every round draws `min(len(first_group), len(second_group))` values from each group. `equalize_samples` must remain true for this primary comparison. The recognition function consumes derived P300 amplitudes, an upstream recording-quality result, and a required Task 23 `BlinkRatioResult`; it applies the Task 24 gate before the P300 statistic. Its RT checks are independent, provisional reports. Learning signal quality remains future Task 30 work; Task 26 should pass its result into recognition. Eye-channel/device names and Fisher-test policy remain unresolved. The two-set interpretation of the probe pictures and approximate duration are marked inferred. Task 25 RT choices require protocol-owner approval; the modified-z cutoff is not an approved IMPRINT threshold. Artifact rejection exists as a standalone processing step and is used by the saved-cohort notebook; a reusable participant pipeline remains unimplemented.

## Extending configuration

Add a new setting to `configs/default.toml`, its typed dataclass in `src/imprint/config/settings.py`, and the explicit parser in `src/imprint/config/loader.py`. Add value and cross-field validation alongside the dataclass that owns the setting, then test loading, invalid values, and behavior in any existing consumer. Pass the validated top-level object through dependency injection; do not add independent defaults or file reads in consumer modules. Keep units explicit in setting names and comments, and label new values as approved, existing, inferred, or undecided.

## Current implementation boundary

All data sources use `imprint.core.Recording`, whose signal array is `(channels, samples)` in volts. Construction validates dimensions, channel metadata, sampling rate, finite values, event bounds, and excludes evaluation-only labels from metadata. It avoids copying the array and marks the handed-off array read-only; callers must not mutate its backing memory through another alias.

`imprint.core.DataSource` defines the common source boundary. Concrete adapters implement `_load()` and return a `Recording`; calling `load()` checks the returned type. The initial synthetic adapter is available as:

```python
from imprint.config import load_config
from imprint.data.synthetic import SyntheticDataSource

source = SyntheticDataSource(load_config())
recording = source.load()
```

The adapter uses central sampling, channel, duration, and seed settings from the validated config. Generic `EYE_HORIZONTAL` and `EYE_VERTICAL` labels identify the two planned eye roles only when exact channel names are unset; they are not approved physical input names. The adapter does not create events or participant condition truth.

A shared Recording/source contract and synthetic generation code exist, including an opt-in provisional Gaussian P300 component and evaluation-only condition-to-profile orchestration. Filtering, epoching, artifact rejection, baseline correction, same-session EOG regression, P300 measurement, bootstrap, and standalone recognition checks are implemented. Tasks 22 and 23 are implemented with synthetic tests; their scientific calibration and real-data validation remain open. Recognition requires derived measurements, validated config, RNG/seed, quality state, and a Task 23 blink summary; optional RT checks are reported separately. A development-only ERP Core P3 event TSV adapter and source-neutral RT candidate extraction are present, but are not wired into a production recording pipeline. Task 25 includes the Part 1 Irrelevance check, RT anomaly screen, and provisional Initial RT Difference implementation; the RT definitions and thresholds require protocol-owner approval. The reusable participant-analysis pipeline, study metrics, report generation, CLI, and end-to-end automated tests remain future work.

### EOG regression and blink ratios (IMPRINT-22/23)

Task 22 is **DONE** as an implemented software task. `processing.eog_regression.EOGRegression` fits centered least-squares EOG-to-brain slopes from caller-selected same-session calibration data and corrects brain channels while preserving eye channels and recording contracts. Synthetic tests cover recovery, P300 preservation, correlated-neural loss, and identity/input handling. No real IMPRINT data validation has been performed; the regression may remove genuine brain activity correlated with EOG. Task 23 consumes preserved eye rows. If a configured bipolar EOG derivation uses a BRAIN reference, detect from the pre-regression recording.

`detect_event_locked_blinks(recording, config=...)` uses the original EOG channel from a `Recording`, or forms a bipolar derivation by subtracting the second of two configured channel names from the first. The first channel must have `EYE` role; the ordered pair encodes polarity. Task 22 preserves all EYE rows, so an EYE-only channel or pair may be read from its corrected `Recording`. If the second channel has `BRAIN` role (for example, a scalp reference), pass the pre-Task-22-regression recording because regression changes brain rows while preserving EYE rows. Set `blink_correction.eog_blink_channel_names` only after the acquisition montage and polarity have been verified. It intentionally defaults to unset because the Imprint device channel names are not approved.

`processing.blink_detection.detect_blink_epoch()` applies a moving-window peak-to-peak rule to volts using the recording's actual sampling frequency. It tests from stimulus onset through `session.picture_duration_ms` (300 ms by default), using preliminary 100 ms windows stepped by 25 ms and a preliminary strict `>100 µV` cutoff. The `100 µV` value is not calibrated or validated for Imprint; it remains provisional until actual IMPRINT recordings and independent blink labels support calibration. Detection extracts only this stimulus-relative interval, so a complete blink interval at a recording edge is usable even if the longer P300 analysis epoch would extend beyond the recording. If the configured interval itself crosses a recording edge, that trial is unusable. These values are experimental starting settings, not a validated Imprint calibration. See the [ERP CORE P3 inspection](reviews/TASK_23_ERP_CORE_INSPECTION.md) for the raw dataset findings and original method. ERP CORE used per-participant parameters and provides no local reference blink flags; its oddball trials do not provide Imprint CIT category ratios.

The detector runs before and independently of `adjust_event_locked_eog()` and `adjust_blink_activity()`, which retain Task 22's original eye signals and perform only optional within-category waveform/scalar mean subtraction. Subtracting a category waveform changes individual trials' peak-to-peak values, so the detector does not classify category-subtracted EOG; no empirical IMPRINT before/after comparison is possible without recordings. `summarize_blink_classifications()` reports blink-positive, blink-negative, unusable, eligible, and positive/eligible proportion for Probe, Irrelevance, and Target separately. Its positive/negative category counts preserve the two cells needed for Task 24's Probe-by-Irrelevance 2×2 table; unusable counts are excluded from the table cells and ratio denominator. A category with zero eligible trials has `None` proportion. `probe_minus_irrelevance_difference` is signed (Probe minus Irrelevance); absolute difference is separate. The existing configured 0.10 is reported as the difference threshold. The Fisher significance alpha remains unspecified in project config (`fisher_significance_level = None`) and must be confirmed before a final Task 24 result can be made.

Unit tests use synthetic signals and verify rule mechanics, category accounting, edge intervals, integer voltage arithmetic, and configuration. They are not real-data accuracy validation. Calibration and independent detector validation still require actual Imprint recordings and reliable blink reference labels; the ERP CORE P3 data inspected here cannot substitute for CIT recordings. Required real data are continuous or epoched IMPRINT CIT recordings with confirmed EOG electrode names/roles, physical reference and polarity, units and sampling rate, event/category timing, preprocessing history, and independently annotated blink-positive/negative/uncertain trials (or reviewable segments for blinded annotation).

### Blink countermeasure check (IMPRINT-24, partial)

`analysis.blink_countermeasure.evaluate_blink_countermeasure(blink_result, config=...)` consumes Task 23's existing `BlinkRatioResult`. It forms the Probe/Irrelevance table in positive/negative order and runs SciPy Fisher exact only when the signed difference is strictly above the Task 23 configured threshold and both Fisher policy settings are explicitly configured. It returns `INCONCLUSIVE` only when the difference exceeds the threshold and the p-value is below alpha. Target is not included. The result exposes the table, difference, p-value, alpha, configured alternative, and each condition's boolean state for audit. Task 24 remains partial because the authoritative Fisher alpha, test alternative/direction, and minimum eligible-count policy have not been approved; the default config deliberately leaves the statistical settings unset.

The project has not specified Fisher alpha or alternative: `fisher_significance_level` and `fisher_test_alternative` both default to `None`. If the ratio difference exceeds threshold while either is unset, the result is `CONFIGURATION_UNRESOLVED`, with no recognition decision. The exact protocol decision required is the significance level and whether Fisher's test is `greater`, `less`, or `two-sided`. Zero eligible Probe or Irrelevance epochs return `INSUFFICIENT_DATA`; no minimum sample count beyond at least one eligible epoch per category has been added.

The participant-level `calculate_recognition_decision()` now requires Task 23's `BlinkRatioResult` and evaluates Task 24 before running the P300 statistic. A triggered countermeasure returns participant `INCONCLUSIVE`; unresolved statistical policy or insufficient blink categories return a result with `result=None`, so no P300 recognition decision is produced. A not-triggered check allows the existing P300 checks to proceed and remains separately available as `RecognitionResult.blink_countermeasure_result`. The project still has no continuous-recording-to-decision orchestrator; callers must explicitly pass the output of Task 22/23 into this API.

### Reaction-time event candidates (IMPRINT-25, Part 2)

`analysis.reaction_time` provides a typed event-linked RT extraction contract separate from P300 recognition. It reports a candidate duration in milliseconds only when event order has exactly one stimulus awaiting response, exactly one subsequent response before the next stimulus, no unsupported event in between, and event row order agrees with available timestamps and sample indices. Timestamp differences are preferred when both event timestamps exist. If timestamps are absent, sample-index differences require an explicitly supplied positive sampling frequency; the synthetic default sampling rate is never assumed. Responses before the first stimulus, missing responses, multiple responses, invalid/non-chronological times, unknown response codes, metadata conflicts, and unmatched/ambiguous events remain explicit in link statuses or issues; invalid records never receive a candidate RT.

`data.erp_core.parse_erp_core_p3_events()` is a development/test adapter for the inspected ERP Core P3 TSV schema. It preserves participant and row identities, stimulus code/file, response code, onset/duration/sample, and reads response correctness from the dataset's `task-P3_events.json` definitions. It is not used by production IMPRINT processing and ERP Core behavior is not scientific validation of the IMPRINT protocol.

`detect_reaction_time_anomalies(extraction, config=...)` applies the experimental within-participant log-RT modified-z screen. The configured `additional_deception_checks.reaction_time_anomaly_modified_z_cutoff` is 3.5, a conventional outlier-labeling cutoff, not a significance level or validated IMPRINT threshold. `reaction_time_anomaly_minimum_valid_trials` is a configurable computational floor (default 3), also provisional. `reaction_time_anomaly_response_policy` makes correctness handling explicit: the provisional default `include_all` includes correct, incorrect, and unknown-correctness responses; `correct_only` excludes incorrect and unknown-correctness links, which remain listed in the result. Neither policy is approved for IMPRINT. The result reports excluded links, policy-excluded links, issues, event identities, and scores. A zero log-RT MAD or fewer than the configured number of scored candidates returns `INSUFFICIENT_DATA`. When supplied to participant recognition, RT data must be accompanied by the participant ID associated with the P300 arrays and it must match the extraction. Since the existing amplitude arrays carry no ID, this is an explicit caller assertion; the function cannot verify that assertion against the upstream source. Missing or mismatched IDs yield `CONFIGURATION_UNRESOLVED`. RT results remain in `checks_dict`; insufficient/unresolved data do not set `investigation_required`, and a detection follows `countermeasure.deception_flag_on_detection`. The main P300 recognition statistic is unchanged.

`evaluate_initial_reaction_time_difference(extraction, config=..., participant_id=...)` implements a provisional engineering interpretation, not an approved scientific protocol: each stimulus is treated as a trial, only its unique valid response with known-correct status is eligible, and the first valid unambiguous pair is represented by the event-linked candidate. It compares Probe and Irrelevance separately within one participant, excludes Target, takes each category's median RT, retains signed `Probe − Irrelevance`, and detects only when the absolute difference is strictly greater than the configured 50 ms. Exactly 50 ms passes. The independent `countermeasure.reaction_time_difference_minimum_valid_trials` default is 3 and is explicitly provisional; it is not shared with the anomaly-screen minimum. Missing, ambiguous, invalid, incorrect, unknown-correctness and excluded Target records remain auditable; either group below its minimum returns `INSUFFICIENT_DATA`. Recognition requires the caller to supply the participant ID matching the P300 arrays; since those arrays carry no identity, alignment remains a caller assertion. Only `DETECTED` can set `investigation_required`, subject to `countermeasure.deception_flag_on_detection`; the P300 statistic is unchanged. Protocol-owner approval is still required for the meaning of “initial,” trial boundaries, group comparison, median aggregation, absolute difference, known-correct-only policy, minimum count, and missing-data semantics. ERP Core supplies technical event-pairing development evidence only. Task 18 is unchanged; the 0.99 threshold remains exclusive to the Part 1 Irrelevance bootstrap check. No RT bootstrap is added. See [the Task 25 RT development review](reviews/TASK_25_ERP_CORE_RT_DEVELOPMENT.md) for ERP Core limits and findings.
The Imprint package provides the validated Recording/event/source contracts, seeded synthetic EEG/P300 generation, processing modules, P300 measurement, data preparation, bootstrap, and participant recognition checks. Multi-participant orchestration is currently assembled only in the executed workflow notebook; standalone Task 26–28 orchestration/report/evaluation modules have been removed.

### Run the 800-participant workflow notebook

Open notebooks/Imprint_800_Participant_Workflow.ipynb in Jupyter and run all cells. The first run creates notebooks/data/imprint_800_participant_cohort.json; later runs load the same IDs and condition assignments. The path is anchored to the repository, not the Jupyter working directory. The notebook processes one full recording at a time and uses the saved cohort seed for participant-scoped signal streams.

The cohort JSON stores evaluation truth and remains separate from recordings and analysis inputs. To intentionally start a new cohort, preserve a copy and move or rename the existing JSON before running. If the saved IDs/counts do not match the notebook design, it stops rather than silently replacing participants.

The notebook displays group outcomes, rejection totals, false-positive/false-negative metrics, and actual checks for one participant per group. It applies configured artifact rejection before baseline correction and P300 measurement, and bypasses the removed Task 26–28 implementations. This synthetic walkthrough is not a validated real-world detector.
