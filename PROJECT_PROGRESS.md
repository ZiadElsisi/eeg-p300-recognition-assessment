# Imprint Project Progress

**Scope:** This document records the Imprint sub-project in `imprint/` only. The separate legacy EEG research workflow at repository root is intentionally outside this audit. Source code is authoritative; the Imprint README, task audit, and configuration comments are supporting evidence, not proof that planned algorithms exist.

**Last inspected:** 2026-12-07 at merge commit `6698367` (`95f39de` + `c49e615`). The merged tree adds Tasks 22–24 EOG/blink handling and keeps Task 16 artifact rejection and the notebook workflow. Current full suite: 340 passed, 12 failed; see §13 and the [38-task audit](</Users/ziadelsisi/Hello World/Projects/Graduation Project /eeg-p300-recognition-assessment/imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md>).

## 1. Project Overview

Imprint is a Python package for a P300 Concealed Information Test (CIT) research workflow. The intended workflow is to obtain continuous EEG, filter and epoch it, reject artifacts, measure P300 responses, make participant-level decisions, and evaluate those decisions against separately stored participant condition truth.

**Current phase:** core recording contracts, synthetic EEG/P300 generation, filtering, epoching, artifact rejection, baseline correction, P300 measurement, bootstrap, recognition checks, and experimental Tasks 22–24 EOG/blink APIs exist. Task 24 is wired into recognition and requires a Task 23 result. The notebook composes the synthetic processing flow; there is no reusable continuous-recording-to-decision orchestrator. The merged tree currently has compatibility/test drift recorded in §13.

**Technologies:** Python 3.11+, NumPy, TOML (`tomllib`), setuptools; pytest is an optional test dependency. Runtime package metadata declares NumPy only. The configured synthetic generator uses NumPy. No MNE/MOABB adapter or hardware integration exists in Imprint.

**Implemented flow:**

```mermaid
flowchart LR
  T[configs/default.toml] --> L[config.load_config]
  L --> C[Validated ImprintConfig]
  C --> E[Evaluation-only experiment orchestration]
  E --> Sch[Generate complete event schedule]
  Sch -->|events determine duration| S[SyntheticDataSource]
  S --> G[Duration-aware signal generator]
  G --> Sum[Background + optional P300]
  E[Evaluation-only condition/profile mapper] -->|numeric profile| Sum
  Sum --> R[Validated Recording]
  P[ParticipantCohort truth] --> E
  Sch --> Ev[StimulusEvent values]
  Ev --> S
  R --> F[Butterworth filtering]
  F --> Ep[Event epoching]
  Ep --> Art[Peak-to-peak artifact rejection]
  Art --> B[Baseline correction]
  B --> M[P300 measurements]
  M --> D[Data preparation by stimulus ID]
  D --> Rec[Recognition and attention checks]
  Rec --> Eval[Notebook condition comparison]
  R -->|optional same-session calibration| EOG[EOG regression]
  R -->|raw configured EOG channels| Blink[Task 23 blink summary]
  Blink --> Gate[Task 24 Fisher gate]
  Gate --> Rec
```

The evaluation-only condition/profile mapper, background and optional P300 generation, synthetic source, shared contracts, and event/participant scheduling paths are implemented. The boxes marked future are architectural destinations, not existing behavior.

## 2. Current Architecture

| Component | Responsibility and location | Receives / produces | Dependencies and consumers | State |
|---|---|---|---|---|
| Configuration | `imprint/src/imprint/config/` and `imprint/configs/default.toml`; explicit TOML parser creates frozen setting dataclasses. | TOML path and optional nested overrides → `ImprintConfig`; can serialize effective settings. | Used by synthetic generation and intended analysis. | Default config loads; all sections are parsed, including `synthetic_p300`. Bootstrap resampling is explicitly `without_replacement` and covered by the config test. |
| Core contracts | `imprint/src/imprint/core/`; `Recording`, `StimulusEvent`, `ChannelInfo`, `DataSource`, and observable-text validation. | Array, sampling rate, channel metadata, event tuple, descriptive metadata → validated recording; label-coded text is rejected from analysis-facing identifiers and metadata. Events carry an item-level `stimulus_id` separately from their per-occurrence `trial_id`. | Synthetic source implements `DataSource`; future sources and processing modules use these contracts. | Implemented baseline. |
| Synthetic EEG | `imprint/src/imprint/data/synthetic/`; background components, P300 component, composition, adapter. | Config plus optional events and numeric response profile → continuous signal `(channels, samples)` in volts; source wraps it in `Recording`. | Uses NumPy and central config. P300 is opt-in and provisional; the generator receives no participant condition. | Implemented signal model; not physiologically validated. |
| Synthetic participant identity and schedule | `data/synthetic/events.py`, `schedule.py`. | Opaque participant ID plus schedule settings → event records without condition data. | Schedule uses config and core event contract only. | Implemented. |
| Evaluation truth | `evaluation/ground_truth.py`. | Participant IDs and exact condition counts → separately serializable cohort; recording ID + cohort → evaluation condition. | Evaluation package depends on the shared `Recording` contract for lookup. No production module depends on it. | Implemented boundary; study-level metrics remain future work. |
| EEG processing | `processing/filtering.py`, `epoching.py`, `artifact_rejection.py`, `baseline.py`, `eog_regression.py`, `blink_detection.py`. | `Recording` or `EpochBatch` plus validated config → filtered/corrected recordings, screened epochs, and event blink measurements. | Filtering, epoching, peak-to-peak rejection, baseline subtraction, calibrated same-session EOG regression, and experimental moving-window EOG screening. No orchestrator sequences all operations. |
| Participant analysis | `analysis/p300.py`, `bootstrap.py`, `data_preparation.py`, `recognition.py`, `blink.py`, `blink_countermeasure.py`, `results.py`. | Processed epochs/Recording and derived amplitudes → measurements, blink summaries, checks, and decisions. | Recognition now requires `blink_ratio_result` and applies Task 24 first. Current pre-merge recognition tests still call the prior signature; see §13. |
| Reporting and CLI | `reporting/`, `cli/`. | Intended reports and commands. | No substantive implementation found. | Not implemented. |
| Future ERP Core source | `data/erp_core/`. | Intended external data adapter. | No adapter implementation found. | Not implemented. |

Boundary: `core/identifiers.py` rejects known condition labels from observable text. This is applied to channel names, event participant/trial/block/stimulus IDs, metadata keys and string values, synthetic participant/recording IDs, and scheduled participant IDs. `ParticipantCondition`, `Participant`, and `ParticipantCohort` remain in `evaluation/ground_truth.py`; production source and schedule APIs accept no truth object. Evaluation joins a Recording to condition truth by validated `participant_id`. Recognition accepts derived P300 amplitudes, quality state, a Task 23 `BlinkRatioResult`, config and RNG/seed provenance; it accepts no truth. Full pipeline isolation remains unverified until Task 26/33 integration tests.

## 3. Repository Structure

```text
imprint/
├── README.md                         Imprint setup, configuration, and boundary notes
├── IMPRINT_38_TASK_PROGRESS_AUDIT.md Current 38-task implementation audit
├── pyproject.toml                    Package metadata and pytest configuration
├── configs/default.toml              Sole project default configuration
├── src/imprint/
│   ├── __init__.py
│   ├── config/                       Typed settings and strict TOML loader
│   ├── core/                         Recording, event, source, and observable-text contracts
│   ├── data/synthetic/               Background EEG, optional P300, schedules, observable source
│   ├── data/erp_core/                Empty adapter package placeholder
│   ├── processing/                   Filtering, epochs, artifact rejection, baseline, EOG regression and blink detector
│   ├── analysis/                     P300/bootstrap/recognition, blink summaries and countermeasure gate
│   ├── evaluation/                   Ground truth and simulation-only response-profile orchestration
│   ├── reporting/                    Reserved for future report API
│   ├── notebooks/                    Executed workflow and persistent participant cohort
│   └── cli/                          Empty package placeholder
└── tests/                            Configuration, recording, source, signal, schedule, and integrated synthetic contract tests
```

`cli`, `reporting`, and `data/erp_core` contain only package markers. The current tree also has standalone artifact rejection, EOG regression, blink detection/summaries, and a Fisher countermeasure gate. `data_preparation.py` imports the measurement contract and groups by `stimulus_id`. The full suite currently fails 12 tests after the merge; see §13. `evaluation/` has ground-truth storage and synthetic generation, but no reusable study-level API. Root `AGENTS.md` defines the cross-tool maintenance protocol for this Imprint memory.

## 4. Implemented Modules

### 4.1 Configuration — `imprint/src/imprint/config/`

- `settings.py` defines frozen dataclasses including measurement-only `P300Settings` and generation-only `SyntheticP300Settings`; the latter validates waveform shape, provisional response levels, trial variability, and per-channel gains.
- Validation covers scalar types/ranges, channel counts and names, Nyquist/filter relationships, epoch/baseline relationships, session trial/block divisibility, configuration cross-field relationships, and generator ranges.
- `loader.py` reads TOML, rejects unknown/missing root sections and unknown keys, applies recursive mapping overrides, explicitly builds typed settings, and exposes `default_config_path()` / `load_config()`.
- `config/__init__.py` exports those settings, loader functions, and `GeneratorConfig(**overrides)`, a compatibility helper backed by central TOML.
- `default.toml` includes a separate `[synthetic_p300]` section and `[synthetic_p300.channel_gains]` table; `[p300]` remains for downstream measurement settings. P300 values are labeled PROVISIONAL.
- The merged loader parses the configured Task 22/23 settings and leaves Fisher alpha/test alternative unset; this is intentional pending a scientific protocol decision. Default config import/load works.
- Some values describe future algorithms only. A configured bootstrap, correction, countermeasure, or reporting option does not mean its algorithm/output exists.

### 4.2 Core — `imprint/src/imprint/core/`

- `events.py`: `EventLabel` has `PROBE`, `IRRELEVANCE`, `TARGET`. Frozen `StimulusEvent` stores participant/trial/block IDs, label, onset seconds, and sample index; validates IDs against known participant-condition labels, validates enum label, finite nonnegative onset, and nonnegative integer sample.
- `identifiers.py`: `validate_observable_text(value, *, field)` normalizes separators/case and rejects known condition-label tokens without importing the evaluation package.
- `recording.py`: `ChannelRole` (`BRAIN`, `EYE`, `OTHER`), frozen `ChannelInfo`, and frozen `Recording`. Channel names and all metadata keys/string leaves are checked for condition labels. Recording data is a real finite NumPy array shaped `(channels, samples)`, with positive sampling rate; channel count must match rows and names be unique. Event sample indices must match onset times at the recording rate and fit within sample bounds. Metadata keys are recursively checked for forbidden truth fields, and nested mappings/sequences are recursively copied and frozen so caller-side mutation cannot insert labels afterward. The signal array remains zero-copy/read-only; callers must not mutate through another alias. Properties: `n_channels`, `n_samples`, `duration_s`, `channel_names`, `signal_unit` (`"V"`).
- `interfaces.py`: abstract `DataSource.load()` calls `_load()` and checks the return is a `Recording`.

### 4.3 Synthetic data — `imprint/src/imprint/data/synthetic/`

- `components.py`: `time_axis`, independent seeded RNG streams, `brain_noise`, `alpha_rhythm`, `line_noise`, and `slow_drift`; component amplitudes are configured in µV and returned in volts. These are approximate components, not validated physiological or spatial models.
- `p300.py`: `P300ResponseProfile` and `generate_p300_component` create a positive Gaussian pulse from each event's `sample_index`, with configurable latency, width, trial amplitude/latency variation, and name-based brain-channel gains. Its explicit finite support ends four width SDs after the peak; latency jitter is bounded to three SDs so the complete support can be budgeted. Output is volts; eye channels receive no neural P300. Waveform parameters are provisional, not validated physiology.
- `generator.py`: `generate_base_recording` returns zeros; `generate_components` returns four background components; `generate_recording(..., duration_s=None)` sums them and, when given events and a profile, adds the optional P300 component. An explicit duration uses `ceil(duration_s * sampling_rate)`; calls without it preserve standalone `SyntheticSettings.n_samples` behavior. Existing no-P300 calls remain supported. The generator receives no cohort or condition.
- `source.py`: `SyntheticDataSource(config=None, *, events=(), participant_id=None, recording_id=None, seed=None, p300_profile=None)` validates IDs and event sample/time correspondence. When events are supplied it calculates recording duration from their actual latest onset plus the picture or enabled P300 margin; with no events it retains the standalone configured duration. It records the realized duration/sample count and whether duration came from a schedule. P300 remains off unless a numeric response profile is passed.
- `events.py` re-exports the shared event model and label. `schedule.py` implements `generate_event_schedule(cfg, participant_id, ...)`: it accepts only an ID, rejects condition-label tokens, and generates seeded label order and onset/sample indices. The 2–3 second interval is onset-to-onset; the picture presentation duration is a final-event margin, not an added inter-trial interval. `required_recording_duration_s` uses the actual maximum event onset and the required final margin.
- `evaluation/synthetic_generation.py` maps evaluation-only participant conditions to numeric response profiles and provides `generate_synthetic_cohort`; when no event mapping is supplied, it creates each complete schedule first. The condition itself never crosses into `SyntheticDataSource`, the P300 component, Recording, or metadata.

### 4.4 Processing and analysis

- `processing/filtering.py` implements a zero-phase Butterworth band-pass filter using SciPy SOS routines; `epoching.py`, `artifact_rejection.py`, and `baseline.py` extract, screen, and correct event epochs. `eog_regression.py` fits centered least-squares EOG-to-brain slopes on caller-selected calibration data and applies the model only within the identified participant/session. Calibration reuse requires explicit opt-in. Regression can remove genuine correlated neural activity and has controlled synthetic tests only, not real-data validation.
- `processing/blink_detection.py` screens configured EOG waveform windows using peak-to-peak amplitude. The channel montage is explicitly configured; detector parameters are preliminary and no IMPRINT reference blink labels are available.
- `analysis/blink.py` reports per-event positive/negative/unusable classifications and per-category counts, denominators, ratios, and Probe-minus-Irrelevance difference. It also has event-linked EOG adjustment. These are experimental and not calibrated on IMPRINT data.
- `analysis/blink_countermeasure.py` checks Task 23 summary consistency, builds the Probe/Irrelevance Fisher table, and reports countermeasure status. A decision requires the configured ratio threshold and Fisher significance. Alpha and alternative remain unresolved, so the default policy withholds a decision when the statistical rule cannot be resolved.
- `analysis/p300.py` defines processed-epoch validation and event-locked P300 window measurements with exclusion records. Its dedicated suite passes (22 tests).
- `analysis/results.py`, `bootstrap.py`, `recognition.py`, and `data_preparation.py` provide decision/check records, injected equal-count bootstrap, P300 recognition gates, and stimulus grouping. Recognition's merged signature requires a `BlinkRatioResult`; nine pre-merge recognition tests fail because they omit that argument. No reusable pipeline sequences filtering through participant decision.

### 4.5 Evaluation-only ground truth — `imprint/src/imprint/evaluation/ground_truth.py`

- `ParticipantCondition` represents five distinct conditions: `KNOWING` (legacy serialized value `KNOWS`), `INNOCENT` (legacy serialized value `DOES_NOT_KNOW`), `COUNTERMEASURES`, `INATTENTIVE`, and `DELIBERATE_PROBE_BLINKERS`. `KNOWS` and `DOES_NOT_KNOW` remain enum aliases for source compatibility. Participant IDs containing a full known condition token are rejected.
- Frozen `Participant` and `ParticipantCohort` store condition truth. Cohorts preserve the existing versioned JSON schema `imprint.synthetic-participant-conditions.v1`; old two-condition values remain readable.
- `assign_participant_conditions()` provides exact-count seeded assignments. `ParticipantCohort.condition_for(participant_id)` retrieves truth in evaluation code. `ground_truth_for_recording(recording, cohort)` joins using `recording.metadata["participant_id"]`, raising on missing/unknown IDs.
- There is intentionally no combined object passed into production. A caller retains the cohort in the evaluation layer and passes individual `Recording` objects into production. The synthetic source's return remains `Recording` only.

### 4.6 Placeholder packages

`data/erp_core`, `reporting`, and `cli` contain only package initializers. A notebook provides synthetic cohort orchestration; standalone participant pipeline/report/study-evaluation APIs remain absent.

### 4.7 Participant analysis and reporting — Tasks 26–27

- Task 26 provides a reusable ParticipantAnalysisPipeline in analysis/pipeline.py.
- The pipeline integrates EOG regression, filtering, epoching,
  artifact rejection, baseline correction, P300 measurement,
  amplitude grouping, blink detection and recognition.
- ParticipantAnalysisResult preserves measurements, exclusions,
  artifact rejection records, blink results and quality status.
- Task 27 provides participant report generation and JSON export
  through reporting/participant.py.
- Public reporting APIs:
  - generate_participant_report(result)
  - save_participant_report(result, output_path)
- Reports preserve unavailable values as null and exclude raw EEG
  arrays and participant-condition ground truth.
- Report schema version: 1.
- Task 26 tests: 45 passed.
- Task 27 tests: 8 passed.
- Combined focused tests: 53 passed.
- Last full-suite run before Task 27: 385 passed, 12 failed.
- Remaining dependencies: approved EOG/Fisher settings,
  additional deception checks and learned recording quality.
- Study-level evaluation (Task 28) remains pending.

### 4.8 Study-level evaluation — Task 28

- Implemented evaluation/study.py.
- evaluate_study(results, cohort) joins participant
  analysis results with evaluation-only ground truth
  using participant_id.
- Reports overall and per-condition outcome summaries.
- Computes confusion matrix, accuracy, sensitivity,
  specificity, precision, F1-score, FPR and FNR.
- Binary metrics are restricted to conclusive KNOWING
  and INNOCENT outcomes.
- Reports inconclusive, unresolved and missing
  outcomes separately.
- Includes coverage metrics and 95% Wilson intervals.
- Rejects duplicate and unknown participant IDs.
- Ground truth remains isolated from participant
  analysis and reporting.

Verification:
- Task 26: 45 tests passed.
- Task 27: 8 tests passed.
- Task 28: 15 tests passed.
- Cross-task integration: 1 test passed.
- Combined focused tests: 69 passed.
- Full suite: 409 passed, 12 pre-existing failures.
- No new test failures introduced.
- Scientific validation on real EEG remains pending.

## 5. Function and API Inventory

The table prioritizes exported APIs and significant internal boundaries. Types below are source-declared where present; otherwise behavior is stated without inventing annotations.

| Name | Location | Parameters / return | Responsibility; dependencies; callers/status |
|---|---|---|---|
| `load_config(path=None, *, overrides=None)` | `config/loader.py` | `str\|Path\|None`, mapping overrides → `ImprintConfig` | Loads default or supplied TOML, applies overrides, builds and validates; uses `_build_config`, settings classes. Public, implemented. |
| `default_config_path()` | `config/loader.py` | none → `Path` | Resolves project `configs/default.toml` with installed-prefix fallback. Used by loader. |
| `GeneratorConfig(**overrides)` | `config/__init__.py` | keyword setting overrides → `SyntheticSettings` | Compatibility constructor through `load_config` + dataclass `replace`; validates. Public, implemented. |
| `ImprintConfig.to_dict()`, `.to_json(indent=2)`, `.save_effective_config(path)` | `config/settings.py` | JSON conversion / path → dict, string, `Path` | Exports effective settings and derived channel/trial counts; optionally includes supplied overrides per reproducibility setting. |
| `DataSource.load()` / abstract `_load()` | `core/interfaces.py` | no explicit arguments → `Recording` | Common adapter boundary and runtime return-type check; source subclasses implement `_load`. |
| `validate_observable_text(value, *, field)` | `core/identifiers.py` | string and field label → `None` or `ValueError` | Rejects normalized known condition labels; reused by core models, synthetic source, schedule, and evaluation participant validation without production-to-evaluation imports. |
| `Recording(data, sampling_rate_hz, channels, events=(), metadata={})` | `core/recording.py` | NumPy array, rate, tuples, mapping → validated immutable wrapper | Validates signal, channel/event consistency, metadata keys/string values against condition labels and forbidden evaluation keys; exposes five properties listed above. Used by `SyntheticDataSource`. |
| `StimulusEvent(participant_id, trial_id, block_id, label, onset_time_s, sample_index, stimulus_id=None)` | `core/events.py` | identity, `EventLabel`, time, index, optional stimulus identity → frozen event | Keeps repeated stimulus identity distinct from trial identity. The scheduler assigns an anonymous stable ID per stimulus across its configured repetitions; omitted IDs fall back to `trial_id` for compatibility. Condition is intentionally absent. |
| `generate_base_recording(cfg)` | `data/synthetic/generator.py` | settings/config → `ndarray` zeros `(channels,samples)` | Allocates float64 signal in volts. |
| `generate_components(cfg, *, seed=None, participant_id=None)` | `data/synthetic/generator.py` | settings/config and optional run identity → `dict[str, ndarray]` | Builds four independently seeded background components from stable named streams. |
| `generate_recording(cfg=None, *, seed=None, participant_id=None, duration_s=None)` | `data/synthetic/generator.py` | optional settings/config, run identity, and explicit duration → `ndarray` | Explicit durations use `ceil(duration_s * sampling_rate)`; omitted duration preserves the standalone configured sample count. |
| `generate_recording(..., events=(), channels=None, p300_profile=None)` | `data/synthetic/generator.py` | config plus optional event/channel/profile values → `ndarray` | Adds P300 only with an explicit label-free profile; scheduled source generation passes the schedule-derived duration. |
| `bootstrap(first_amplitudes, second_amplitudes, first_group_name, second_group_name, *, config, rng, seed)` | `analysis/bootstrap.py` | Two finite real 1D amplitude arrays, names, validated config, injected RNG, seed provenance → `BootstrapResult` | Preserves the original equal-count rule: both groups use the smaller input count. Uses the selected `without_replacement` method and returns the shared sample count. |
| `calculate_recognition_decision(probe_amplitudes, irrelevant_amplitudes, irrelevant_dict, target_amplitude, recording_quality, *, config, rng, seed, blink_ratio_result)` | `analysis/recognition.py` | Derived P300 amplitude groups, quality flag, validated config/RNG/seed, and Task 23 `BlinkRatioResult` → `RecognitionResult` | Applies Task 24 before the P300 recognition statistic. A trigger is INCONCLUSIVE; unresolved Task 24 policy yields no recognition decision. No ground-truth input. |
| `EOGRegression.fit(calibration_recording, *, config)` / `.transform(recording, *, allow_calibration_recording=False)` | `processing/eog_regression.py` | Same-session volts recordings and validated config → fitted correction / corrected Recording | Calibrates EOG-to-brain slopes and corrects brain channels. Controlled synthetic tests only; no real-data validation. |
| `detect_event_locked_blinks(recording, *, config)` / `summarize_blink_classifications(...)` | `analysis/blink.py` | Recording or per-event EOG waveforms and config → `BlinkRatioResult` | Reports event statuses and category denominators/ratios using configured channel derivation and preliminary threshold/window settings. |
| `evaluate_blink_countermeasure(blink_result, *, config)` | `analysis/blink_countermeasure.py` | Task 23 result and config → auditable countermeasure status/table/p-value | Requires protocol-specified Fisher alpha and alternative before a significance-based decision can be made. |
| `P300ResponseProfile`, `generate_p300_component(...)` | `data/synthetic/p300.py` | numeric response amplitudes, settings, events, named channels, explicit Generator → volts array | Generates event-locked Gaussian pulses from event sample indices, applies per-name gains, selects countermeasure-associated Irrelevance trials, and adds trial variation. No condition/cohort dependency. |
| `ProcessedEpochs`, `P300Measurement`, `P300Exclusion`, `P300MeasurementSet`, `measure_p300(epochs, config)` | `analysis/p300.py` | preprocessed `(epochs, channels, times)` array in volts plus validated `ImprintConfig` → measurements/exclusions | Validates epoch timing, channel/event metadata and units; carries `stimulus_id` into each measurement/exclusion; calculates the mean on configured brain channel and half-open window; accounts for each epoch as measured or excluded. |
| `data_preparation(p300_measurement_set)` | `analysis/data_preparation.py` | `P300MeasurementSet` → probe, target, and Irrelevance amplitudes plus per-stimulus Irrelevance groups | Uses shared `EventLabel` and groups Irrelevance values by the propagated `stimulus_id`. |
| `component_rngs(cfg, *, seed=None, participant_id=None)` | `data/synthetic/components.py` | settings and optional run identity → RNG dict | Uses stable stream IDs and hashed participant key; independent of stream/participant generation order. |
| `RNGPlan` | `data/synthetic/randomness.py` | root seed, optional participant ID → named generators/provenance | Stable stream IDs, SHA-256 participant key, SeedSequence and PCG64 generators; no global RNG state. |
| `brain_noise`, `alpha_rhythm`, `line_noise`, `slow_drift` | `data/synthetic/components.py` | config + `np.random.Generator` → float64 array | Generate approximate independent component arrays; implementation details in §4.3. |
| `SyntheticDataSource.__init__(config=None, *, events=(), participant_id=None, recording_id=None, seed=None)` | `data/synthetic/source.py` | config, optional event schedule and root seed override | Supplied events determine duration from actual onset times and the longest required final margin (picture, configured analysis epoch, or enabled P300 support); no-event calls use configured standalone duration. Metadata records realized duration and sample count. |
| `SyntheticDataSource(..., p300_profile=None)` | `data/synthetic/source.py` | optional label-free P300 response profile | Opt-in event-related composition; source remains backward compatible when omitted. Metadata records P300 enabled state and a profile digest, never condition labels. |
| `ParticipantCohort.save(path)`, `.load(path)`, `.to_dict()`, `.from_dict(data)`, `.condition_for(participant_id)` | `evaluation/ground_truth.py` | path/object/ID → serialized cohort or condition | Evaluation-only truth store; JSON schema remains `imprint.synthetic-participant-conditions.v1`. |
| `assign_participant_conditions(participant_ids, condition_counts, *, seed)` | `evaluation/ground_truth.py` | sequence, mapping, seed → `ParticipantCohort` | Enforces unique IDs and exact counts; seeded permutation preserves ID order while shuffling allocation across five conditions. |
| `ground_truth_for_recording(recording, cohort)` | `evaluation/ground_truth.py` | `Recording`, cohort → `ParticipantCondition` | Evaluation-only join on opaque `participant_id`; rejects invalid recording/cohort and unknown IDs. |
| `response_profile_for_condition(condition, settings)`, `generate_synthetic_cohort(config, cohort, events_by_participant=None, *, seed=None)` | `evaluation/synthetic_generation.py` | evaluation condition/cohort plus optional event schedules → profile or `dict[str, Recording]` | Generates schedules before recordings when omitted; maps truth to numeric profiles only in evaluation orchestration. |
| `generate_event_schedule(cfg, participant_id, n_probe=None, n_irrelevance=None, n_target=None, first_event_onset_s=None, inter_event_interval_s=None, trials_per_block=None, seed=None)` | `data/synthetic/schedule.py` | config, string ID, optional counts/timing → `list[StimulusEvent]` | Does not accept truth-bearing objects; rejects known condition labels in ID and generates event labels/timing with bounds/collision validation. |

Important class attributes: `ChannelInfo(name, role, unit=None)`; evaluation-only `Participant(participant_id, condition)`; `ParticipantCohort(participants, seed)`. Settings dataclass fields are defined in `config/settings.py` and their defaults come from TOML, not constructors with local defaults.

## 6. Data Flow and Component Interactions

1. `load_config()` reads `configs/default.toml` unless a path is supplied; nested overrides are merged before typed construction and validation.
2. Full experiment orchestration creates a complete event schedule for each participant before source generation. `generate_event_schedule()` uses named participant-scoped event randomness; changing signal length does not change that stream.
3. `SyntheticDataSource` receives the schedule and optional numeric P300 profile. It validates event sample/time correspondence and derives duration from actual event onset times plus the longest required final margin: picture presentation, configured analysis epoch, or enabled P300 support. Standalone calls without events still use `[synthetic].duration_s`.
4. The generator calculates `n_samples = ceil(duration_s * config.signal.sampling_rate)`, passes that explicit count to background components and P300, and sums signals in volts. The `Recording` validates channels, event bounds, and event sample indices against onset times and sampling rate. Metadata records realized duration and sample count.
5. Evaluation simulation orchestration may consult `ParticipantCohort`, map each condition to a numeric response profile, and pass only that profile to `SyntheticDataSource`. The cohort remains stored separately.
6. The notebook composes filtering, epoching, artifact rejection, baseline correction, P300 measurement, grouping, and recognition for its synthetic cohort. Separately, Tasks 22–24 expose EOG regression, blink summaries, and a blink countermeasure gate; callers must sequence/pass those results explicitly. There is no reusable recording-to-decision orchestrator. Evaluation later joins completed outputs to condition truth by participant ID.

## 7. Configuration System

`imprint/configs/default.toml` is the single default source. `load_config(path=None, overrides=None)` uses Python 3.11 `tomllib`; no YAML config is present. It rejects missing/unknown sections and unknown keys, then dataclass validation rejects invalid values and inconsistent fields.

Settings include: acquisition channel/rate/unit; filtering; epoch/baseline intervals; artifact thresholds; P300 measurement; bootstrap decision parameters; blink correction; countermeasures; session composition/timing; synthetic generator; reproducibility capture; proxy-label policy; and reporting output path/format. Some settings are consumed by implemented modules; reporting, ERP Core and CLI consumers remain absent.

The selected bootstrap policy is `without_replacement`. The default TOML comment and config test now reflect this decision.

To add a setting, update `configs/default.toml`, its typed dataclass in `src/imprint/config/settings.py`, the explicit parser in `src/imprint/config/loader.py`, relevant cross-field validation, tests, and any actual consumer. Inject the validated `ImprintConfig`; do not introduce secondary config reads. Label values as approved, existing/provisional, inferred, or unresolved in TOML comments as appropriate.

Known documented config mismatch: top-level repository `README.md` says Imprint has `default.yaml`, while the actual Imprint README, loader, package data, and file tree use `configs/default.toml`. That top-level README is outside this task's Imprint-only edit scope.

## 8. Architectural Decisions and Constraints

| Decision / constraint | Reason or evidence | Consequence / affected modules |
|---|---|---|
| Canonical continuous data is volts and `(channels, samples)`. | `Recording` contract and generator conversions. | All sources/consumers must conform; `core/recording.py`, synthetic components/source. |
| Share `Recording`, `StimulusEvent`, and `DataSource` contracts across sources. | Core module implementation and Imprint README. | Future ERP Core/hardware adapters should implement `_load()` and return Recording. |
| Load defaults centrally and inject immutable typed config. | Loader, frozen settings, package README. | Add settings through TOML, parser, typed model, validation; consumers should not read files independently. |
| Condition truth is defined in the evaluation package and stored separately from recordings/events. | `evaluation/ground_truth.py`, shared observable-text validation, source return type, ID-only schedule API, and recognition signature. | Known condition labels are rejected from observable IDs, channels, event identifiers, and metadata. Recognition accepts derived measurements, quality state and a Task 23 result, never truth; pipeline-level truth isolation awaits Tasks 26 and 33. |
| Schedule generation accepts only an opaque participant ID. | Prevents passing truth-bearing `Participant` objects into observable event construction. | `generate_event_schedule` API now takes `participant_id: str`; callers must pass IDs. |
| Ground-truth types are imported from the evaluation package. | Keeps canonical condition/cohort definitions outside synthetic generation modules. | Previous `imprint.data.synthetic.participant` and top-level synthetic truth exports were removed; import from `imprint.evaluation.ground_truth` or `imprint.evaluation`. |
| Zero-copy Recording array is marked read-only. | Current implementation/docs. | Caller must not mutate backing array through aliases after handoff. |
| Synthetic P300 is opt-in and provisional. | `p300.py`, `SyntheticP300Settings`, and evaluation-only orchestration. | Gaussian pulses create controlled event-related test responses; this is not a validated physiological model or complete CIT simulation. |
| Generic eye names are semantic placeholders. | Source comments and TOML/README. | Hardware channel names remain unresolved; don't treat placeholders as acquisition inputs. |

## 9. Completed Tasks

The latest task-by-task status is maintained in `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`. Following the merge, counts are 22 DONE, 0 REGRESSED, 5 PARTIAL, 10 NOT DONE, and 1 NOT VERIFIED. Tasks 22 and 23 now have implementations and focused tests; Task 24 is partial because Fisher alpha and test alternative are unresolved. Task 20 still consumes an upstream quality decision; learned quality assessment remains a proposed Task 30 subtask. Task 26's reusable orchestrator and Task 33's automated end-to-end truth-isolation tests remain open.

## 10. Current Development Status

| Component / task | Status | Evidence-based implementation summary |
|---|---|---|
| Typed config and TOML loader | Implemented | Strict typed loader accepts the default TOML, including `synthetic_p300`; config tests verify the chosen `without_replacement` bootstrap policy. |
| Recording, event, data source contracts | Implemented | Validated models and adapter boundary exist. |
| Synthetic background components | Implemented, limited model | Noise, alpha, line interference, drift in volts with deterministic participant-scoped named streams; source metadata persists seed/config provenance. Spatial physiology is not modeled; the event-related P300 is a separate optional component. |
| Synthetic P300 component | Implemented, provisional and opt-in | Gaussian pulses align to supplied event sample indices; evaluation orchestration maps five conditions to numeric profiles; trial variation and name-based channel gains use a dedicated stream. This is not physiologically validated. |
| IMPRINT-11 reproducibility | Implemented; one test expectation is stale after merge | Stable per-participant streams cover background, schedules, P300, and recognition; the RNG provenance test does not expect the added `recognition` stream. |
| IMPRINT-12 synthetic generator tests | Tests present; two known failures | Schedule-duration test expects the old picture-only margin; the current implementation also budgets the analysis epoch. A separate source-text assertion matches explanatory docstring text. |
| IMPRINT-10 ground-truth isolation | Implemented and component-tested | Truth types live under evaluation; five conditions; recording join by ID; known label strings are rejected from observable source IDs, events, channel names, and metadata. Pipeline-level integration tests are deferred to Tasks 26 and 33. |
| Synthetic participant assignment | Implemented | Evaluation-only versioned truth record and exact seeded assignment across five conditions. |
| Synthetic stimulus event schedule | Implemented | Seeded label ordering, timing, sample conversion, block IDs; accepts ID only. |
| EEG filtering | Implemented and tested | Butterworth SOS zero-phase filter tests pass in the current full suite. |
| Epoching, artifact rejection, and baseline correction | Implemented | The notebook applies configured rejection between epoching and baseline correction; dedicated automated rejection tests remain for Task 35. |
| P300 measurement and participant recognition | Implemented modules; notebook orchestration only | Notebook runs these modules for the requested 800-person simulation; no standalone Task 26 pipeline is retained. |
| Participant reporting | Not implemented as a standalone API | Notebook presents group tables and sample checks; Task 27 implementation is deferred. |
| Epoching and baseline correction | Implemented and tested | Targeted tests pass; artifact rejection remains unimplemented. |
| P300 measurement and participant recognition | Measurement/bootstrap/decision implemented; recording integration incomplete | Recognition requires Task 23 output and applies the Task 24 gate before the P300 statistic. A recording-to-decision orchestrator remains unimplemented. |
| ERP Core and hardware sources | Not started | ERP Core package marker only; no adapter. Task 30 will also implement a learned recording-quality assessment during ERP Core work; Task 26 will pass its result to Task 20's existing boolean gate. |
| IMPRINT-22 EOG regression | Implemented and unit-tested | Standalone same-session correction with controlled synthetic recovery/P300-preservation tests. No recording-pipeline orchestration or real EEG/EOG validation. |
| IMPRINT-23 blink ratio | Implemented with experimental settings | Moving-window EOG peak-to-peak screening and per-category counts/ratios. Preliminary 100 ms window, 25 ms step and strict >100 µV threshold; channel derivation must be set after montage confirmation. No IMPRINT reference labels or real-data calibration. |
| IMPRINT-24 blink countermeasure | Partial; protocol configuration unresolved | Consumes Task 23 counts/proportions, validates their consistency, builds the Probe/Irrelevance 2×2 table, and gates recognition. Both strict ratio difference >0.10 and Fisher significance are required. Alpha, alternative, direction/minimum-data policy remain to confirm. Local review: `imprint/reviews/TASK_24_25_REVIEW.pdf` (ignored). |
| IMPRINT-25 additional deception checks | Partial | Dominant per-stimulus Irrelevance P300 check can set `investigation_required`. Reaction-time helpers remain `pass` stubs. Four parsed `[countermeasure]` settings have no consumer. Local review: `imprint/reviews/TASK_24_25_REVIEW.pdf` (ignored). |
| Blink/EOG synthesis | Not started | No blink or eye artifact generation. |
| Recording-to-decision workflow | Partial | The notebook composes synthetic stages, and Task 24 is wired into the recognition function, but there is no reusable orchestrator. |
| Reporting, CLI, ERP Core, hardware | Not started | Package markers only; no reusable report/evaluation API, ERP Core adapter, or validated board map. |

## 11. Known Limitations and Outstanding Issues

- Current post-merge full suite: **340 passed, 12 failed** (`pipenv run pytest -q` from `imprint/`). Nine recognition tests omit the newly required `blink_ratio_result`; one schedule test expects the old final-duration margin; one provenance test omits the new `recognition` RNG stream; one P300 source-text assertion matches explanatory docstring text. Do not treat the old 285/1 result as current.
- The revised notebook run uses 480 event epochs per participant, injects the same 10 controlled bursts into Fz for every condition, rejects them using the configured 150 µV threshold, and measures P300 only on accepted epochs. The refreshed outcome matrix and FP/FN metrics are in the notebook outputs. These results measure agreement with provisional simulation assumptions, not real-world condition detection.
- `data_preparation.py` now imports its measurement/event types and groups by `stimulus_id`. Recognition remains standalone from recording preprocessing and its pre-merge tests have not been updated to the merged signature.
- Imprint cannot yet perform its intended scientific CIT analysis end to end.
- Synthetic P300 uses an assumed positive Gaussian waveform and provisional amplitudes, width, latency, condition mapping, and spatial gains. It is a controlled test signal, not validated physiology. Blink artifacts, spatial covariance, channel coupling, and a full participant variability model are absent.
- The 48 seeded signal/noise/repetition conditions and 800-person design shown in the user-provided study graphic are not implemented; this task maps five participant truth categories to response profiles and does not define that separate design grid.
- `[synthetic].duration_s` remains the standalone no-schedule duration (10 seconds by default); it does not constrain event-scheduled experiments. Approximate session minutes remain informational. Full cohort orchestration now creates schedules before signal generation.
- The inter-picture interval is interpreted by the implemented scheduler as onset-to-onset. The Gaussian has explicit four-SD post-peak support and latency jitter is clipped at three SD; these finite-support choices make full-window allocation possible but remain simulation assumptions.
- Known condition-label leakage through string IDs/metadata is now rejected by shared core validation, including source IDs, scheduled IDs, event IDs, channel names, and metadata string values. The standalone recognition API accepts only derived amplitudes and quality state, not truth; future integration must verify the full decision path preserves the boundary. Arbitrary encodings or aliases that do not contain a known condition token cannot be inferred by this validator.
- Eye-channel labels are generic placeholders; physical channel/device names are undecided.
- Task 23 uses one experimental rule across categories. Its 100 ms window, 25 ms step, >100 µV threshold, 0–picture-duration interval and calibration policy are preliminary, not validated for IMPRINT. Available config and the downloaded architecture document do not specify an acquisition montage, physical EOG names, units beyond the package's volts contract, or polarity. A derivation using a BRAIN reference must screen the pre-Task-22-regression Recording. ERP CORE participant settings are not universal defaults. Independent validation requires real IMPRINT CIT EOG and trusted trial-level blink labels or reviewable segments for blinded annotation.
- Task 24 alpha and test direction remain unresolved (`fisher_significance_level = None`, `fisher_test_alternative = None`). If the difference exceeds threshold while either is unset, the result is `CONFIGURATION_UNRESOLVED`; the participant workflow returns no recognition decision. The scientific protocol must specify alpha and one of `greater`, `less`, or `two-sided`.
- Task 24 currently accepts one eligible blink trial per group and uses signed Probe-minus-Irrelevance difference with a strict threshold. Confirm intended direction, minimum eligible sample count, and unresolved/disabled-test semantics from the protocol before calling it complete.
- Task 25's `evaluate_irrelevant_vs_irrelevant()` uses `additional_deception_checks.deception_checks_threshold` and always compares each item with pooled remaining items. The `[countermeasure]` settings `irrelevance_comparison_threshold`, `reaction_time_difference_threshold_ms`, `compare_against_remaining_irrelevance`, and `deception_flag_on_detection` are parsed but have no analysis consumer. `detect_reaction_time_anomalies()` and `evaluate_initial_reaction_time_difference()` are `pass` stubs; event records have no response-time data contract.
- Some configured analysis values are prospective. Bootstrap policy is `without_replacement`; Fisher-test alpha and alternative remain unspecified.
- `Recording` makes its array read-only but cannot prevent mutation through an external writable alias; callers must follow its ownership contract.
- Synthetic generator validation covers background signals, provisional P300, schedules, source/Recording contracts, and truth separation. The notebook composes filtering through recognition with artifact rejection. Its controlled Fz bursts demonstrate rejection; they are not a physiological blink model. Blink simulation, reaction-time analysis, and learned signal-derived quality remain absent.

## 12. Next Development Tasks

These are known missing responsibilities, not an invented priority order:

| Objective | Relevant modules / reuse | Dependencies and constraints |
|---|---|---|
| Calibrate and validate Task 23 blink ratios | `processing/blink_detection.py`, `analysis/blink.py`, actual IMPRINT recordings | Confirm EOG montage/reference/polarity, preprocessing and event timing; obtain blinded reference annotations; estimate parameters with a shared Probe/Irrelevance rule. ERP CORE P3 is methodological context only. |
| Finalize Task 24 statistical policy and participant pipeline use | `analysis/blink_countermeasure.py`, `BlinkCorrectionSettings`, scientific protocol | Confirm authoritative Fisher alpha and alternative; set them from protocol. Build the future recording-to-decision orchestrator around the tested Task 22/23/24 APIs. |
| Complete Task 25 additional deception checks | `analysis/recognition.py`, `CountermeasureSettings`, `AdditionalDeceptionChecksSettings`, approved Task 25 protocol | Specify reaction-time observations, comparison groups, thresholds, missing-data behavior, and decision effect. Resolve unused settings and avoid adding response-time fields/defaults without an approved contract. See the local ignored `imprint/reviews/TASK_24_25_REVIEW.pdf`. |
| Add blink and eye-artifact model | `data/synthetic/components.py`, `SyntheticSettings`, `StimulusEvent` | Requires decisions on timing/amplitudes and eye-channel behavior; maintain volts and deterministic seeds. |
| Define the 48-level signal/noise/repetition study grid | synthetic config, evaluation orchestration, `ParticipantCohort` | Keep the factor matrix separate from the five truth categories; record simulation profiles and participant assignment reproducibly. |
| Replace brittle P300 source-text assertion | `tests/test_synthetic_p300.py` | Assert actual import/parameter boundaries instead of rejecting any source mention of evaluation. |
| Add automated artifact-rejection unit coverage | `tests/`, `processing/artifact_rejection.py` | Cover threshold equality/exceedance, selected channels, retained event order, and empty/all-rejected cases; this belongs to Task 35. |
| Implement ERP Core adapter and recording-quality assessment (Task 30) | `data/erp_core/`, `DataSource`, `Recording`, local quality-learning proposal | Requires actual data format/licensing/source details and mappings. During this task, define blind quality labels/rubric, implement quality features and a participant-grouped validated model, and emit an auditable quality decision for Task 26. Do not train from participant conditions or recognition outcomes. |
| Implement reports and orchestration | `reporting/`, `cli/`, reproducibility/report settings | Must serialize effective config/provenance and connect completed stages. |

## 13. Testing and Verification

- Test framework: pytest. Tests cover configuration, Recording/source contracts, synthetic generation, processing, P300 measurement, bootstrap/recognition, and Tasks 22–24.
- Packaging config in `imprint/pyproject.toml`: pytest `testpaths = ["tests"]`, `pythonpath = ["src"]`.
- Documented commands from `imprint/`: `python -m pip install -e ".[test]"` and `python -m pytest`.
- Existing tests cover config parsing/validation, Recording contracts, source behavior, synthetic signal properties/reproducibility, participant truth, and event scheduling. IMPRINT-12 adds integrated checks for recording contracts, and the P300 tests verify event-aligned Gaussian behavior, configurable waveform/channel settings, explicit source composition, condition-profile relationships over repeated trials, participant and stream reproducibility, and the production/evaluation truth boundary.
- Focused P300 generation/config command from `imprint/`: `pipenv run pytest -q tests/test_config.py tests/test_synthetic_p300.py` — **37 passed** in the earlier verified snapshot; this does not cover the newer `analysis/p300.py` measurement tests.
- Current post-merge full suite from `imprint/`: `pipenv run pytest -q` — **340 passed, 12 failed**. Nine recognition tests omit required `blink_ratio_result`; `test_schedule_duration_uses_real_last_onset_and_not_approximate_minutes` expects the older final margin; `test_synthetic_source_persists_seed_rng_and_effective_config_provenance` omits the new `recognition` stream; `test_production_p300_generator_does_not_accept_evaluation_truth` has the known brittle source-text assertion. The earlier 285/1 and focused suite results are historical snapshots only.
- The focused Task 22–24 implementation runs recorded earlier passed (most recent Task 23/22/config run: 74 passed; Task 24 implementation run: 79 passed). They predate the current merge-wide run and do not replace the 340/12 result above.
- Physical hardware, acquisition timing, and external ERP Core integration are untested/not available in this package.
- The merge commit `6698367` has a clean worktree. Its first parent is `95f39de` and second parent is `c49e615`; post-merge tests reveal the compatibility issues above. No implementation files were changed during this audit.

## 14. Development Environment

- Imprint requires Python `>=3.11`; it uses standard-library `tomllib`.
- `imprint/pyproject.toml` runtime dependencies: `numpy>=1.24`, `scipy>=1.11`; optional `test` extra: `pytest>=8.0`; build backend: setuptools (`setuptools>=68`).
- Root `Pipfile` separately pins the legacy repository environment. It is not Imprint's package dependency declaration.
- Install and run Imprint tests from its directory using commands in §13. The package uses a `src/` layout.
- `SyntheticDataSource()` and generator compatibility helpers load `configs/default.toml`; pass `load_config(...)` to inject overrides.
- No Imprint CLI or runnable end-to-end application entry point exists.

## 15. Change History

| Date | Change | Components | Verification |
|---|---|---|---|
| 2026-12-01 | Established root AI protocol and Imprint-only implementation memory after inspecting current Imprint files; documented pre-existing uncommitted state without changing implementation. | `AGENTS.md`, `PROJECT_PROGRESS.md` | Documentation/source inspection only; no tests run. |
| 2026-12-01 | Implemented the initial IMPRINT-10 boundary: moved truth types to evaluation, added five conditions and recording lookup, changed schedule API to ID-only, removed synthetic truth exports, and added isolation tests. Subsequent audit found condition-coded IDs remain accepted at observable boundaries. | `evaluation/ground_truth.py`, `evaluation/__init__.py`, `data/synthetic/__init__.py`, removed `data/synthetic/participant.py`, `data/synthetic/schedule.py`, `tests/test_sources.py`, `tests/test_synthetic_events.py`, `PROJECT_PROGRESS.md` | `pipenv run pytest` from `imprint/`: 146 passed; audit status is partial. |
| 2026-12-01 | Re-audited IMPRINT-10 and updated the 38-task audit: identified condition-coded identifiers as a remaining observable leakage path; downgraded IMPRINT-10 to partial. | `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, `PROJECT_PROGRESS.md` | Static source/API review; finding was subsequently fixed. |
| 2026-12-01 | Rejected known condition-label leaks in observable text using a shared core validator; recursively froze metadata to prevent later nested mutation; added regression tests for source IDs, event identity fields, channel names, and metadata. | `core/identifiers.py`, `core/recording.py`, `core/events.py`, `data/synthetic/source.py`, `data/synthetic/schedule.py`, `evaluation/ground_truth.py`, Imprint tests, this file, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md` | `pipenv run pytest` from `imprint/`: 172 passed. |
| 2026-12-01 | Implemented IMPRINT-11 reproducibility for existing stochastic paths: named independent streams keyed by root seed and participant, event stream isolation, source seed override, and Recording seed/config provenance; documented limitations for future stochastic modules. | `data/synthetic/randomness.py`, components/generator/source/schedule, Imprint tests, README, project progress, task audit | `pipenv run pytest -q` from `imprint/`: 175 passed. |
| 2026-12-01 | Completed IMPRINT-12 automated checks for implemented synthetic contracts: integrated source shape/rate/channels/Pz, event attachment/counts/bounds, five-condition evaluation isolation, cohort reproducibility, metadata validation, and component RNG stream independence. No simulator features were added. | `tests/test_synthetic_recording_contract.py`, `tests/test_synthetic_eeg.py`, `PROJECT_PROGRESS.md`, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md` | Focused suite: 131 passed; full `pipenv run pytest -q` from `imprint/`: 180 passed, 0 failed, 0 skipped. |
| 2026-12-01 | Added opt-in provisional event-locked Gaussian P300 generation with a dedicated RNG stream, event-sample alignment, per-channel gains, trial variability, configurable response profiles, and evaluation-only five-condition profile orchestration. Preserved background-only generation when no profile is supplied; documented all response assumptions as provisional. | `config/settings.py`, `config/loader.py`, `configs/default.toml`, `data/synthetic/p300.py`, `generator.py`, `source.py`, `randomness.py`, `evaluation/synthetic_generation.py`, P300/config/source tests, README, progress docs | Focused P300/config suite: 37 passed; full `pipenv run pytest -q` from `imprint/`: 199 passed, 0 failed, 0 skipped. |
| 2026-12-01 | Made full experiment EEG duration schedule-derived: evaluation orchestration now creates complete schedules first; source duration uses actual final onset plus picture/P300 support; generator passes a ceiling-rounded explicit sample count through every component. Kept 10-second standalone behavior, added realized duration provenance, enforced event time/index consistency, and bounded P300 support to four width SDs with jitter clipped at three SDs. | `data/synthetic/schedule.py`, `components.py`, `generator.py`, `source.py`, `p300.py`, `evaluation/synthetic_generation.py`, `core/recording.py`, `configs/default.toml`, `tests/test_schedule_duration.py`, recording/source/P300 tests, README, audit | Full `pipenv run pytest -q` from `imprint/`: 205 passed, 0 failed, 0 skipped. Includes a generated 480-event session. |
| 2026-12-02 | Fixed Task 17 testability by allowing the already-parsed `synthetic_p300` config section; confirmed P300 measurement contract and tests. Updated audit status and retained participant integration as future work. | `config/loader.py`, `analysis/p300.py`, `tests/test_p300.py`, audit and progress records | `tests/test_p300.py`: 22 passed. Broader config/synthetic-P300 tests: 37 passed, 2 failed for existing config expectation/source-text assertion discrepancies. |
| 2026-12-04 | Re-audited all Imprint tasks after the Task 17 fix and refreshed implementation and verification status. | `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, `PROJECT_PROGRESS.md` | At that snapshot, full suite: 261 passed, 1 failed. Focused recording/filtering/epoching/baseline/P300 suite: 87 passed. |
| 2026-12-04 | Confirmed bootstrap resampling behavior as `without_replacement`; aligned the default TOML comment and config test, and marked Task 03 DONE. | `imprint/configs/default.toml`, `imprint/tests/test_config.py`, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, this file | Config tests: 27 passed. Full suite: 261 passed, 1 unrelated source-text assertion failed. |
| 2026-12-04 | Confirmed Task 10's component-level observable boundary and moved decision-pipeline isolation testing to Tasks 26 and 33. | Recording/source/event/synthetic P300 tests, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, this file | Condition-label rejection and no-truth-field assertions pass. The grouped run has one unrelated brittle source-text assertion failure; end-to-end tests are deferred until the Task 26 pipeline exists. |
| 2026-12-04 | Implemented Task 18's initial equal-count bootstrap flow and API/input tests. A later restoration reverted the optional unequal-count extension while retaining import, config/RNG injection, and selected-method fixes. | `analysis/bootstrap.py`, `analysis/results.py`, `config/settings.py`, `tests/test_bootstrap.py`, audit and progress records | Current equal-count behavior is covered by bootstrap tests; see the later restoration note. |
| 2026-12-04 | Completed Task 19 compatibility fix while preserving its existing decision/check logic: repaired package imports, injected config/RNG/seed provenance, adapted bootstrap calls, and added behavior tests. | `analysis/recognition.py`, `tests/test_recognition.py`, audit and progress records; local review in `imprint/reviews/` | Recognition/bootstrap suite: 24 passed. Full suite: 285 passed, 1 unrelated brittle source-text assertion failed. |
| 2026-12-04 | Restored Nour's original Task 18 equal-count sampling rule (`min` of the two input sizes) and singular result field; kept the import, injected dependency, and no-replacement validation fixes. Updated tests, docs, and the local before/after review. | `analysis/bootstrap.py`, `analysis/results.py`, `config/settings.py`, `tests/test_bootstrap.py`, `imprint/reviews/TASK_18_BEFORE_AFTER.md` | Bootstrap, recognition, and config focused suite: 51 passed. |
| 2026-12-04 | Moved recording-quality learning into Task 30 as a subtask of ERP Core implementation. Marked Task 20 DONE for its tested INCONCLUSIVE gates; Task 26 owns passing Task 30's future result into the existing boolean gate. Updated the local proposal accordingly. | `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, `imprint/reviews/RECORDING_QUALITY_LEARNING_IDEA.pdf`, this file | Documentation/planning only; no quality model, ERP Core adapter, or pipeline was implemented. |
| 2026-12-04 | Added item-level `stimulus_id` to the shared event contract, generated repeated anonymous stimulus IDs in synthetic schedules, propagated the ID through P300 measurements/exclusions, and repaired data preparation to group Irrelevance amplitudes by stimulus using the shared `EventLabel`. | `core/events.py`, `data/synthetic/schedule.py`, `analysis/p300.py`, `analysis/data_preparation.py`, Imprint README and this file | Implementation reviewed; tests were not run. Existing event construction remains compatible by defaulting omitted stimulus IDs to each event's `trial_id`. |
| 2026-12-04 | Marked Task 21 DONE for its implemented and tested standalone Target-attention check; moved its recording-pipeline integration into Task 26 and updated audit counts. | `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, this file | Planning/status update only; no code or tests changed. |
| 2026-12-04 | Implemented a provisional Task 26 recording-to-recognition pipeline and Task 27 JSON participant report using the current components. Added event timing/channel metadata to epochs and a dedicated recognition RNG stream. Scheduled duration now covers the configured final analysis epoch. Artifact rejection, EOG/blink, reaction-time, learned quality, and study evaluation remain omitted for this current-stage view. | `analysis/pipeline.py`, `processing/epoching.py`, `processing/baseline.py`, `data/synthetic/randomness.py`, `data/synthetic/schedule.py`, `reporting/participant.py`, Imprint README, task audit and this file | A seeded full 480-event demo wrote a JSON report and returned NOT_RECOGNISE: rate 0.812 vs 0.90 threshold; Target attention passed (0.983) and the per-stimulus Irrelevance check flagged a difference (0.997 vs 0.99). Quality was caller-supplied True. No tests were run. Tasks 26/27 are marked done for the requested provisional scope and must be revisited for their full version. |
| 2026-12-04 | Fixed participant report generation when the pipeline is executed as a script: moved `ParticipantAnalysisResult` to a shared canonical module imported by both pipeline and reporting, avoiding duplicate `__main__` versus package class identities. | `analysis/pipeline.py`, `analysis/pipeline_result.py`, `reporting/participant.py`, this file | Static review and `git diff --check` only; runtime was not rerun. |
| 2026-12-04 | Implemented Task 28 evaluation-only study comparison. It reports per-condition decisions and missingness, then computes KNOWING-vs-INNOCENT binary metrics with explicit denominators and Wilson intervals; other conditions remain descriptive because their expected binary target is unspecified. | `evaluation/study.py`, `evaluation/__init__.py`, Imprint README, task audit and this file | Static review, Python compilation, and `git diff --check`; tests were not added or run. Intervals assume independent participants. |
| 2026-12-04 | Added and executed a notebook-owned 800-participant synthetic workflow with 200 Know, 200 Innocent, 200 Countermeasures, and 200 Not Attending participants; omitted Probe blinkers. The notebook composes existing Imprint modules directly and bypasses the prior Task 26–28 orchestration/report/evaluation helpers. | `imprint/notebooks/Imprint_800_Participant_Workflow.ipynb`, Imprint README and this file | Full run completed for 800 participants × 480 events. This earlier run had no artifact-rejection stage: 480 P300 measurements and zero measurement exclusions per participant; 537/800 (67.1%) transparent-rule accuracy. Superseded by the artifact-rejection run below. Synthetic design only; no tests were run. |

| 2026-12-04 | Removed standalone Task 26 participant pipeline, Task 27 report writer, and Task 28 study evaluator at the user's direction; retained the notebook workflow. Persisted its exact cohort roster and changed the notebook to load/validate it on later runs. | imprint/notebooks/Imprint_800_Participant_Workflow.ipynb, imprint/notebooks/data/imprint_800_participant_cohort.json, removed standalone modules, README, audit and this file | The earlier full run remains representative for the same fixed cohort seed. Participant assignments are now saved; signals are regenerated reproducibly. No tests were run. |
| 2026-12-04 | Implemented Task 22 standalone same-session EOG calibration and correction. Added synthetic recovery, P300 preservation, correlated-neural loss and input/identity checks. Participant pipeline and real-data validation remain open. | `processing/eog_regression.py`, `tests/test_eog_regression.py`, task audit, this file | Focused 11 passed. Full suite 272 passed, 1 known docstring assertion failed, 0 skipped. |
| 2026-12-05 | Fixed session identity comparison and numerical centering in Task 22. Implemented the event-linked category adjustment portion of Task 23. Blink measurement, counting and proportion definitions remain outstanding. | `processing/eog_regression.py`, `analysis/blink.py`, corresponding tests, audit and this file | Focused 73 passed. Full suite 285 passed, 1 pre-existing failure. |
| 2026-12-05 | Clarified that Task 23 produces event-linked EOG waveforms or adjusted supplied values. Documented the required blink-positive criterion, numerator, denominator and trial eligibility. Extended waveform tests across all categories and both adjustment settings, including EOG availability. Task 23 remains PARTIAL. | Imprint README, `analysis/blink.py`, `tests/test_blink.py`, this file | Focused 86 passed. Full suite 288 passed, 1 known synthetic-P300 docstring assertion failed, 0 skipped. |
| 2026-12-07 | Implemented experimental Task 23 moving-window EOG PTP screening, explicit montage configuration, per-category positive/negative/unusable/eligible counts and ratios, and Probe–Irrelevance difference reporting. Inspected local ERP CORE P3 recordings and documented their methodological limits; no IMPRINT recording or independent blink labels were found. | `processing/blink_detection.py`, `analysis/blink.py`, config, tests, README, `imprint/reviews/TASK_23_ERP_CORE_INSPECTION.md`, audit and this file | Focused Task 23/22/config tests: 69 passed at implementation; subsequent Task 23 acceptance review: 71 passed. Full Imprint suite at review: 305 passed, 1 existing source-text assertion failed. Detector settings remain preliminary and no real-data validation is claimed. |
| 2026-12-07 | Re-searched local requirements and data locations; confirmed the acquisition config still has no physical EOG mapping and project config has no authoritative Fisher alpha. Implemented the initial Task 24 Fisher countermeasure gate over Task 23 results, with explicit missing-alpha and insufficient-data statuses; documented that both Fisher alpha and test alternative remain unset pending protocol confirmation. | `analysis/blink_countermeasure.py`, `tests/test_blink_countermeasure.py`, Task 23 tests/docs, task audit, this file | Focused Task 23/24, Task 22 and config suite: **79 passed**. Full Imprint suite: **313 passed, 1 failed** on the existing synthetic-P300 source-text assertion. No IMPRINT data or reference labels were found. |

| 2026-12-07 | Final Task 23 implementation audit corrected stimulus-interval boundary handling and protected peak-to-peak calculation from integer overflow/non-finite results. Clarified acquisition evidence gaps, raw-EOG input requirements, and real-data validation needs. | `processing/blink_detection.py`, `analysis/blink.py`, `tests/test_blink_detection.py`, Imprint README, task audit, this file | Focused Task 23, Task 22 regression and config suite: **74 passed**. Full suite: **316 passed, 1 unrelated failure** on the existing synthetic-P300 source-text assertion. |

| 2026-12-04 | Implemented configured peak-to-peak artifact rejection and integrated it into the persistent-cohort workflow notebook before baseline correction and P300 measurement. Added a condition-independent controlled artifact to 10 trials per participant so rejection, epoch accounting, and downstream metrics are visible. Created the Task 16 completion entry and documented automated rejection test coverage as remaining Task 35 work. | `imprint/src/imprint/processing/artifact_rejection.py`, `processing/__init__.py`, `imprint/notebooks/Imprint_800_Participant_Workflow.ipynb`, `imprint/README.md`, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, this file | Full notebook execution completed with the persisted 800-person cohort. Each participant had 480 epochs, 10 rejected and 470 accepted/P300 measurements (8,000 rejected total). Transparent rule accuracy was 542/800 (67.8%); rendered Markdown tables, confusion matrix, per-class error metrics, and sample checks are saved in the notebook. One-participant smoke run independently showed 10 rejected at 222–242 µV on Fz; a forced all-rejected smoke run returned INCONCLUSIVE with no P300 measurements. No pytest tests were run; Task 33/35 automated coverage remains outstanding. |

| 2026-12-04 | Corrected the notebook interpretation so a failed attention gate maps to `NOT_ATTENDING_FLAG` only when the probe-count and recording-quality gates pass; unusable recordings remain `INCONCLUSIVE`. Added separate raw recognition-decision and interpreted-condition tables, clarified example output, and reran the saved cohort. | `imprint/notebooks/Imprint_800_Participant_Workflow.ipynb`, this file | Full 800-person run completed. Raw INCONCLUSIVE counts: Know 6, Innocent 6, Countermeasures 7, Not Attending 150. Interpreted not-attending flags: 6, 6, 7, and 150 respectively. Interpreted accuracy: 542/800 (67.8%). All code cells executed and rendered Markdown tables saved. No pytest tests were run. |
| 2026-12-07 | Re-audited current Imprint source and corrected the stale configuration-loader blocker: the current loader parses both evaluation sections and has no import-time `load_config()` call. Updated audit metadata; this was a static review only. | `config/loader.py`, this file, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md` | No tests or notebook execution were run. Historical suite/notebook results remain as previously recorded and are not current verification. |
| 2026-12-07 | Reconciled the progress memory after merge `6698367`: documented merged Tasks 22–24, corrected stale task/module descriptions and task counts, and recorded the current full-suite failures. | `PROJECT_PROGRESS.md`, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md` | `pipenv run pytest -q` from `imprint/`: 340 passed, 12 failed. No source or test files changed; notebook not rerun. |
| 2026-12-07 | Reviewed Task 24 and Task 25 implementations against source, config, tests, and existing notes; documented implemented behavior, unresolved protocol choices, unused settings, reaction-time stubs, and a completion checklist in the local review PDF. | `imprint/reviews/TASK_24_25_REVIEW.pdf` (ignored), this file, `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md` | Static review only; no behavior or tests changed. Latest full suite remains 340 passed, 12 failed. |
