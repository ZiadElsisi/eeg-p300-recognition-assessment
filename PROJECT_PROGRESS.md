# Imprint Project Progress

**Scope:** This document records the Imprint sub-project in `imprint/` only. The separate legacy EEG research workflow at repository root is intentionally outside this audit. Source code is authoritative; the Imprint README, task audit, and configuration comments are supporting evidence, not proof that planned algorithms exist.

**Last inspected:** 2026-12-07, coordinated Task 22/23/24 integration review. Focused Tasks 22–24/config tests: **93 passed**. Full Imprint suite: **327 passed, 1 existing unrelated failure**. [Task audit](imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md)

## 1. Project Overview

Imprint is a Python package for a P300 Concealed Information Test (CIT) research workflow. The intended workflow is to obtain continuous EEG, filter and epoch it, reject artifacts, measure P300 responses, make participant-level decisions, and evaluate those decisions against separately stored participant condition truth.

**Current phase:** core recording contracts, synthetic EEG/P300 code, filtering, epoching, baseline correction, Task 22 EOG regression, Task 23 blink screening, Task 24 countermeasure gate, P300 measurement, bootstrap and participant recognition checks exist. The Tasks 22/23/24 APIs integrate at participant recognition; a continuous-recording-to-decision pipeline remains unbuilt.

**Technologies:** Python 3.11+, NumPy, TOML (`tomllib`), setuptools; pytest is an optional test dependency. Runtime package metadata declares NumPy and SciPy. The configured synthetic generator uses NumPy. No MNE/MOABB adapter or hardware integration exists in Imprint.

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
  R --> F[Filtering prototype; no connected analysis pipeline]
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
| EEG processing | `processing/filtering.py`, `epoching.py`, `baseline.py`, `eog_regression.py`. | `Recording` plus validated settings → filtered Recording and baseline-corrected event epochs. | Zero-phase Butterworth SOS filter; event-window extraction; baseline subtraction. | Filtering, epoching, and baseline targeted suites pass (65 tests together with Recording tests); artifact rejection is absent. |
| Participant analysis | `analysis/p300.py`, `analysis/bootstrap.py`, `analysis/data_preparation.py`, `analysis/recognition.py`, `analysis/results.py`. | Processed epochs and validated config -> P300 measurements; P300 groups plus Task 23 blink ratios -> Task 24 gate then participant recognition. | Recognition preserves its P300 statistic and withholds output for unresolved Task 24 state. Automatic recording-to-decision orchestration is unimplemented. |
| Reporting and CLI | `reporting/`, `cli/`. | Intended reports and commands. | No substantive implementation found. | Not implemented. |
| Future ERP Core source | `data/erp_core/`. | Intended external data adapter. | No adapter implementation found. | Not implemented. |

Boundary: `core/identifiers.py` rejects known condition labels from observable text. This is applied to channel names, event participant/trial/block/stimulus IDs, metadata keys and string values, synthetic participant/recording IDs, and scheduled participant IDs. `ParticipantCondition`, `Participant`, and `ParticipantCohort` remain in `evaluation/ground_truth.py`; production source and schedule APIs accept no truth object. Evaluation joins truth to a Recording by its validated `participant_id`. The standalone recognition decision accepts only derived amplitude arrays, config, RNG/seed provenance, and an upstream quality flag; full pipeline isolation remains unverified until Task 26/33 integration tests.

## 3. Repository Structure

```text
imprint/
├── README.md                         Imprint setup, configuration, and boundary notes
├── IMPRINT_38_TASK_PROGRESS_AUDIT.md Prior task-by-task audit (dated 2026-11-26)
├── pyproject.toml                    Package metadata and pytest configuration
├── configs/default.toml              Sole project default configuration
├── src/imprint/
│   ├── __init__.py
│   ├── config/                       Typed settings and strict TOML loader
│   ├── core/                         Recording, event, source, and observable-text contracts
│   ├── data/synthetic/               Background EEG, optional P300, schedules, observable source
│   ├── data/erp_core/                Empty adapter package placeholder
│   ├── processing/                   Filtering, epoching, baseline correction, EOG regression; no artifact rejection
│   ├── analysis/                     Tested P300/bootstrap/recognition; data preparation remains incomplete
│   ├── evaluation/                   Ground truth and simulation-only response-profile orchestration
│   ├── reporting/                    Empty package placeholder
│   └── cli/                          Empty package placeholder
└── tests/                            Configuration, recording, source, signal, schedule, and integrated synthetic contract tests
```

`cli`, `reporting`, and `data/erp_core` contain only package markers. `processing/` has tested filtering, epoching, and baseline code. `analysis/p300.py` implements measurement with 22 passing tests; bootstrap has 15 tests; recognition has focused decision and gate tests and accepts injected config/RNG. Data preparation still has undefined types. `evaluation/` has ground-truth storage and synthetic generation, but no study-level metrics. Root `AGENTS.md` defines the cross-tool maintenance protocol for this Imprint memory.

## 4. Implemented Modules

### 4.1 Configuration — `imprint/src/imprint/config/`

- `settings.py` defines frozen dataclasses including measurement-only `P300Settings` and generation-only `SyntheticP300Settings`; the latter validates waveform shape, provisional response levels, trial variability, and per-channel gains.
- Validation covers scalar types/ranges, channel counts and names, Nyquist/filter relationships, epoch/baseline relationships, session trial/block divisibility, configuration cross-field relationships, and generator ranges.
- `loader.py` reads TOML, rejects unknown/missing root sections and unknown keys, applies recursive mapping overrides, explicitly builds typed settings, and exposes `default_config_path()` / `load_config()`.
- `config/__init__.py` exports those settings, loader functions, and `GeneratorConfig(**overrides)`, a compatibility helper backed by central TOML.
- `default.toml` includes a separate `[synthetic_p300]` section and `[synthetic_p300.channel_gains]` table; `[p300]` remains for downstream measurement settings. P300 values are labeled PROVISIONAL.
- **Current blocker:** TOML also contains `[attention_evaluation]` and `[additional_deception_checks]`, but `_build_config()` does not allow or parse those sections. `loader.py` runs `config = load_config()` during import, so importing `imprint.config` raises before callers can use any config path or override.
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

### 4.5 Processing and analysis prototypes

- `processing/filtering.py` implements a zero-phase Butterworth band-pass filter using SciPy SOS routines; `processing/epoching.py` extracts event-centered epochs; and `processing/baseline.py` applies baseline correction. Their tests and Recording tests pass together (65 passed). Filter order remains provisional (4).
- `analysis/p300.py` defines processed-epoch validation and event-locked P300 window measurements with exclusion records. Its dedicated suite passes (22 tests).
- `analysis/results.py` defines the participant result and check contracts. `analysis/bootstrap.py` implements the configured equal-count/no-replacement comparison. `analysis/recognition.py` implements Probe/Irrelevance recognition, Target-attention and per-Irrelevance checks; it now requires Task 23 `BlinkRatioResult`, applies Task 24 before the P300 statistic, returns INCONCLUSIVE only on a triggered rule, and returns `result=None` if Task 24 policy or data are unresolved. `analysis/data_preparation.py` groups P300 measurements by event category and stimulus identity.
- `analysis/blink.py` performs moving-window blink screening on original event-locked EOG and summarizes positive, negative, unusable, eligible, and ratio outputs separately for Probe, Irrelevance, and Target. Only a stimulus test interval crossing recording edges is unusable; a longer P300 epoch crossing an edge does not invalidate an otherwise complete blink interval. Unusable epochs are excluded from ratios. A derivation with a BRAIN reference must use the pre-Task-22-regression recording. Detector settings and EOG montage remain preliminary/unresolved, with no real IMPRINT validation.
- `analysis/blink_countermeasure.py` implements Task 24 over `BlinkRatioResult`: it verifies category proportions and signed difference against raw counts, constructs the Probe/Irrelevance 2-by-2 table, and computes Fisher exact only after alpha and test alternative are explicitly configured. Both strict difference above threshold and significance are required for INCONCLUSIVE; unresolved policy or insufficient data withhold a recognition decision.
- Task 22/23/24 APIs compose through Recording, BlinkRatioResult, and the participant recognition gate. Automatic recording loading, filtering, epoching, calibration selection and continuous-recording orchestration remain absent; artifact rejection is also not implemented.

### 4.4 Evaluation-only ground truth — `imprint/src/imprint/evaluation/ground_truth.py`

- `ParticipantCondition` represents five distinct conditions: `KNOWING` (legacy serialized value `KNOWS`), `INNOCENT` (legacy serialized value `DOES_NOT_KNOW`), `COUNTERMEASURES`, `INATTENTIVE`, and `DELIBERATE_PROBE_BLINKERS`. `KNOWS` and `DOES_NOT_KNOW` remain enum aliases for source compatibility. Participant IDs containing a full known condition token are rejected.
- Frozen `Participant` and `ParticipantCohort` store condition truth. Cohorts preserve the existing versioned JSON schema `imprint.synthetic-participant-conditions.v1`; old two-condition values remain readable.
- `assign_participant_conditions()` provides exact-count seeded assignments. `ParticipantCohort.condition_for(participant_id)` retrieves truth in evaluation code. `ground_truth_for_recording(recording, cohort)` joins using `recording.metadata["participant_id"]`, raising on missing/unknown IDs.
- There is intentionally no combined object passed into production. A caller retains the cohort in the evaluation layer and passes individual `Recording` objects into production. The synthetic source's return remains `Recording` only.

### 4.4 Placeholder packages

`data/erp_core`, `reporting`, and `cli` contain only package initializers. Processing includes tested filtering, epoching, baseline correction, EOG regression, and experimental blink screening. Artifact rejection, participant pipeline, study-level metrics, blink countermeasure decisions, report generation, CLI, and end-to-end orchestration remain absent.

## 5. Function and API Inventory

The table prioritizes exported APIs and significant internal boundaries. Types below are source-declared where present; otherwise behavior is stated without inventing annotations.

| Name | Location | Parameters / return | Responsibility; dependencies; callers/status |
|---|---|---|---|
| `load_config(path=None, *, overrides=None)` | `config/loader.py` | `str\|Path\|None`, mapping overrides → `ImprintConfig` | Loads default or supplied TOML, applies overrides, builds and validates; uses `_build_config`, settings classes. Public, implemented. |
| `default_config_path()` | `config/loader.py` | none → `Path` | Resolves project `configs/default.toml` with installed-prefix fallback. Used by loader. |
| `GeneratorConfig(**overrides)` | `config/__init__.py` | keyword setting overrides → `SyntheticSettings` | Compatibility constructor through `load_config` + dataclass `replace`; validates. Public, implemented. |
| `ImprintConfig.to_dict()`, `.to_json(indent=2)`, `.save_effective_config(path)` | `config/settings.py` | JSON conversion / path → dict, string, `Path` | Exports effective settings and derived channel/trial counts; optionally includes supplied overrides per reproducibility setting. |
| `detect_event_locked_blinks`, `summarize_blink_classifications`, `BlinkRatioResult`, `CategoryBlinkRatio` | `analysis/blink.py`; `processing/blink_detection.py` | Recording or event-to-EOG mapping, rate and validated config → per-event states and category ratios | Screens original EOG; unusable trials are excluded from eligibility; reports Probe/Irrelevance difference and Target separately. Parameters preliminary; no real IMPRINT validation. |
| `evaluate_blink_countermeasure`, `BlinkCountermeasureResult`, `BlinkCountermeasureStatus` | `analysis/blink_countermeasure.py` | Task 23 result and validated config -> contingency table, Fisher p-value and gate state | Validates Task 23 counts/proportions; requires explicit alpha and test alternative to run Fisher; Target excluded. Missing policy or zero-eligible groups yield explicit no-decision states. |
| `adjust_blink_activity`, `adjust_event_locked_eog`, `CategoryActivity` | `analysis/blink.py` | Complete event-linked measurements or Task 22 Recording and validated config → category means and adjusted trials | Separate optional within-label waveform mean subtraction; never used as input to blink screening. |
| `EOGRegression.fit(calibration_recording, *, config)` / `.transform(recording, *, allow_calibration_recording=False)` | `processing/eog_regression.py` | Continuous Recording in volts → fitted model → fresh Recording | All EYE channels predict all BRAIN channels. EYE/OTHER, events, channel order, rate and metadata are preserved. |
| `DataSource.load()` / abstract `_load()` | `core/interfaces.py` | no explicit arguments → `Recording` | Common adapter boundary and runtime return-type check; source subclasses implement `_load`. |
| `validate_observable_text(value, *, field)` | `core/identifiers.py` | string and field label → `None` or `ValueError` | Rejects normalized known condition labels; reused by core models, synthetic source, schedule, and evaluation participant validation without production-to-evaluation imports. |
| `Recording(data, sampling_rate_hz, channels, events=(), metadata={})` | `core/recording.py` | NumPy array, rate, tuples, mapping → validated immutable wrapper | Validates signal, channel/event consistency, metadata keys/string values against condition labels and forbidden evaluation keys; exposes five properties listed above. Used by `SyntheticDataSource`. |
| `StimulusEvent(participant_id, trial_id, block_id, label, onset_time_s, sample_index, stimulus_id=None)` | `core/events.py` | identity, `EventLabel`, time, index, optional stimulus identity → frozen event | Keeps repeated stimulus identity distinct from trial identity. The scheduler assigns an anonymous stable ID per stimulus across its configured repetitions; omitted IDs fall back to `trial_id` for compatibility. Condition is intentionally absent. |
| `generate_base_recording(cfg)` | `data/synthetic/generator.py` | settings/config → `ndarray` zeros `(channels,samples)` | Allocates float64 signal in volts. |
| `generate_components(cfg, *, seed=None, participant_id=None)` | `data/synthetic/generator.py` | settings/config and optional run identity → `dict[str, ndarray]` | Builds four independently seeded background components from stable named streams. |
| `generate_recording(cfg=None, *, seed=None, participant_id=None, duration_s=None)` | `data/synthetic/generator.py` | optional settings/config, run identity, and explicit duration → `ndarray` | Explicit durations use `ceil(duration_s * sampling_rate)`; omitted duration preserves the standalone configured sample count. |
| `generate_recording(..., events=(), channels=None, p300_profile=None)` | `data/synthetic/generator.py` | config plus optional event/channel/profile values → `ndarray` | Adds P300 only with an explicit label-free profile; scheduled source generation passes the schedule-derived duration. |
| `bootstrap(first_amplitudes, second_amplitudes, first_group_name, second_group_name, *, config, rng, seed)` | `analysis/bootstrap.py` | Two finite real 1D amplitude arrays, names, validated config, injected RNG, seed provenance → `BootstrapResult` | Preserves the original equal-count rule: both groups use the smaller input count. Uses the selected `without_replacement` method and returns the shared sample count. |
| `calculate_recognition_decision(..., blink_ratio_result, *, config, rng, seed)` | `analysis/recognition.py` | Derived P300 amplitude groups, upstream quality flag, Task 23 result, validated config and injected RNG → `RecognitionResult` | Requires Task 23 output; applies Task 24 before the unchanged P300 statistic. Triggered returns INCONCLUSIVE; unresolved/insufficient returns `result=None`; not-triggered continues existing checks. No ground-truth input. |
| `P300ResponseProfile`, `generate_p300_component(...)` | `data/synthetic/p300.py` | numeric response amplitudes, settings, events, named channels, explicit Generator → volts array | Generates event-locked Gaussian pulses from event sample indices, applies per-name gains, selects countermeasure-associated Irrelevance trials, and adds trial variation. No condition/cohort dependency. |
| `ProcessedEpochs`, `P300Measurement`, `P300Exclusion`, `P300MeasurementSet`, `measure_p300(epochs, config)` | `analysis/p300.py` | preprocessed `(epochs, channels, times)` array in volts plus validated `ImprintConfig` → measurements/exclusions | Validates epoch timing, channel/event metadata and units; carries `stimulus_id` into each measurement/exclusion; calculates the mean on configured brain channel and half-open window; accounts for each epoch as measured or excluded. |
| `data_preparation(p300_measurement_set)` | `analysis/data_preparation.py` | `P300MeasurementSet` → probe, target, and Irrelevance amplitudes plus per-stimulus Irrelevance groups | Uses shared `EventLabel` and groups Irrelevance values by the propagated `stimulus_id`. |
| `component_rngs(cfg, *, seed=None, participant_id=None)` | `data/synthetic/components.py` | settings and optional run identity → RNG dict | Uses stable stream IDs and hashed participant key; independent of stream/participant generation order. |
| `RNGPlan` | `data/synthetic/randomness.py` | root seed, optional participant ID → named generators/provenance | Stable stream IDs, SHA-256 participant key, SeedSequence and PCG64 generators; no global RNG state. |
| `brain_noise`, `alpha_rhythm`, `line_noise`, `slow_drift` | `data/synthetic/components.py` | config + `np.random.Generator` → float64 array | Generate approximate independent component arrays; implementation details in §4.3. |
| `SyntheticDataSource.__init__(config=None, *, events=(), participant_id=None, recording_id=None, seed=None)` | `data/synthetic/source.py` | config, optional event schedule and root seed override | Supplied events determine duration from actual onset times and final margin; no-event calls use configured standalone duration. Metadata records realized duration and sample count. |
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
3. `SyntheticDataSource` receives the schedule and optional numeric P300 profile. It validates event sample/time correspondence and derives duration from actual event onset times plus the final picture margin or longer enabled P300 support. Standalone calls without events still use `[synthetic].duration_s`.
4. The generator calculates `n_samples = ceil(duration_s * config.signal.sampling_rate)`, passes that explicit count to background components and P300, and sums signals in volts. The `Recording` validates channels, event bounds, and event sample indices against onset times and sampling rate. Metadata records realized duration and sample count.
5. Evaluation simulation orchestration may consult `ParticipantCohort`, map each condition to a numeric response profile, and pass only that profile to `SyntheticDataSource`. The cohort remains stored separately.
5. Production receives only the `Recording` returned by `DataSource.load()`. Evaluation later calls `ground_truth_for_recording(recording, cohort)` to join by ID. No implemented component currently transforms the Recording into epochs or computes participant decisions.

## 7. Configuration System

`imprint/configs/default.toml` is the single default source. `load_config(path=None, overrides=None)` uses Python 3.11 `tomllib`; no YAML config is present. It rejects missing/unknown sections and unknown keys, then dataclass validation rejects invalid values and inconsistent fields.

Settings include: acquisition channel/rate/unit; filtering; epoch/baseline intervals; artifact thresholds; P300 measurement; bootstrap decision parameters; blink correction; countermeasures; session composition/timing; synthetic generator; reproducibility capture; proxy-label policy; reporting output path/format. These settings document planned workflows even though those consumers are absent.

The selected bootstrap policy is `without_replacement`. The default TOML comment and config test now reflect this decision.

To add a setting, update `configs/default.toml`, its typed dataclass in `src/imprint/config/settings.py`, the explicit parser in `src/imprint/config/loader.py`, relevant cross-field validation, tests, and any actual consumer. Inject the validated `ImprintConfig`; do not introduce secondary config reads. Label values as approved, existing/provisional, inferred, or unresolved in TOML comments as appropriate.

Known documented config mismatch: top-level repository `README.md` says Imprint has `default.yaml`, while the actual Imprint README, loader, package data, and file tree use `configs/default.toml`. That top-level README is outside this task's Imprint-only edit scope.

### IMPRINT-22 calibration and application

The caller passes a validated `ImprintConfig` to fit. The existing regression method and eye-channel setting govern availability. No configuration keys, dependencies, or analysis thresholds were added. The caller selects permitted calibration samples and records their provenance. Never fit on held-out samples. Supply the same participant (metadata or consistent event IDs) and session (metadata `session_id`, falling back to acquisition `recording_id`). Separate recordings within a session should carry the same session ID and distinct recording IDs.

Centered, column-scaled multi-response least squares estimates one slope per EYE/BRAIN pair. Transform subtracts the target EOG deviation from the **calibration** mean multiplied by those slopes. The model retains slopes, means, sample count, channel layout, sampling rate and identity. Shared acquisition IDs, overlapping arrays and identical calibration bytes require explicit same-recording opt-in. Correct provenance for relabelled or derived segments remains the caller's responsibility.

Unavailable correction raises `EOGRegressionUnavailable` for disabled EOG use, absent roles, constant predictors, insufficient fit samples or unstable fits. Identity, layout, rate and finite data are checked. A processing exception does not assign a recognition outcome. Coefficients assume stable additive linear coupling within the session. Neural activity correlated with EOG during calibration can be subtracted. Blink detection, fitting-window selection, real-data validation and pipeline placement remain open.

## 8. Architectural Decisions and Constraints

| Decision / constraint | Reason or evidence | Consequence / affected modules |
|---|---|---|
| Canonical continuous data is volts and `(channels, samples)`. | `Recording` contract and generator conversions. | All sources/consumers must conform; `core/recording.py`, synthetic components/source. |
| Share `Recording`, `StimulusEvent`, and `DataSource` contracts across sources. | Core module implementation and Imprint README. | Future ERP Core/hardware adapters should implement `_load()` and return Recording. |
| Load defaults centrally and inject immutable typed config. | Loader, frozen settings, package README. | Add settings through TOML, parser, typed model, validation; consumers should not read files independently. |
| Condition truth is defined in the evaluation package and stored separately from recordings/events. | `evaluation/ground_truth.py`, shared observable-text validation, source return type, ID-only schedule API, and standalone recognition signature. | Known condition labels are rejected from observable IDs, channels, event identifiers, and metadata. Recognition accepts derived measurements only; pipeline-level truth isolation awaits Tasks 26 and 33. |
| Schedule generation accepts only an opaque participant ID. | Prevents passing truth-bearing `Participant` objects into observable event construction. | `generate_event_schedule` API now takes `participant_id: str`; callers must pass IDs. |
| Ground-truth types are imported from the evaluation package. | Keeps canonical condition/cohort definitions outside synthetic generation modules. | Previous `imprint.data.synthetic.participant` and top-level synthetic truth exports were removed; import from `imprint.evaluation.ground_truth` or `imprint.evaluation`. |
| Zero-copy Recording array is marked read-only. | Current implementation/docs. | Caller must not mutate backing array through aliases after handoff. |
| Synthetic P300 is opt-in and provisional. | `p300.py`, `SyntheticP300Settings`, and evaluation-only orchestration. | Gaussian pulses create controlled event-related test responses; this is not a validated physiological model or complete CIT simulation. |
| Generic eye names are semantic placeholders. | Source comments and TOML/README. | Hardware channel names remain unresolved; don't treat placeholders as acquisition inputs. |

## 9. Completed Tasks

The latest 38-task audit is `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md` (Tasks 22–23 updated 2026-12-05). Counts: 19 DONE, 0 REGRESSED, 6 PARTIAL, 12 NOT DONE, and Task 29 NOT VERIFIED. Tasks 03, 10, 17, 18, 19, and 20 are DONE. Task 20's INCONCLUSIVE gates consume an upstream quality decision; learning that decision is now a subtask of ERP Core Task 30. Task 26 will wire it into the participant pipeline. Task 10's component-level truth boundary is tested; pipeline-level truth-isolation coverage remains assigned to Tasks 26 and 33.

## 10. Current Development Status

| Component / task | Status | Evidence-based implementation summary |
|---|---|---|
| Typed config and TOML loader | Implemented | Strict typed loader accepts the default TOML, including `synthetic_p300`; config tests verify the chosen `without_replacement` bootstrap policy. |
| Recording, event, data source contracts | Implemented | Validated models and adapter boundary exist. |
| Synthetic background components | Implemented, limited model | Noise, alpha, line interference, drift in volts with deterministic participant-scoped named streams; source metadata persists seed/config provenance. Spatial physiology is not modeled; the event-related P300 is a separate optional component. |
| Synthetic P300 component | Implemented, provisional and opt-in | Gaussian pulses align to supplied event sample indices; evaluation orchestration maps five conditions to numeric profiles; trial variation and name-based channel gains use a dedicated stream. This is not physiologically validated. |
| IMPRINT-11 reproducibility | Implemented and tested | Stable per-participant streams cover background, schedules, and P300; the full suite completes with two unrelated expectation failures. |
| IMPRINT-12 synthetic generator tests | Tests present; suite has one failure | Contract and 480-event schedule-duration tests exist; a source-text assertion fails because it also matches explanatory docstring text. |
| IMPRINT-10 ground-truth isolation | Implemented and component-tested | Truth types live under evaluation; five conditions; recording join by ID; known label strings are rejected from observable source IDs, events, channel names, and metadata. Pipeline-level integration tests are deferred to Tasks 26 and 33. |
| Synthetic participant assignment | Implemented | Evaluation-only versioned truth record and exact seeded assignment across five conditions. |
| Synthetic stimulus event schedule | Implemented | Seeded label ordering, timing, sample conversion, block IDs; accepts ID only. |
| EEG filtering | Implemented and tested | Butterworth SOS zero-phase filter tests pass in the current full suite. |
| Epoching and baseline correction | Implemented and tested | Targeted tests pass; artifact rejection remains unimplemented. |
| P300 measurement and participant recognition | Measurement/bootstrap/decision implemented; recording integration incomplete | Recognition requires Task 23 output and applies the Task 24 gate before the P300 statistic. A recording-to-decision orchestrator remains unimplemented. |
| ERP Core and hardware sources | Not started | ERP Core package marker only; no adapter. Task 30 will also implement a learned recording-quality assessment during ERP Core work; Task 26 will pass its result to Task 20's existing boolean gate. |
| IMPRINT-22 EOG regression | Implemented and unit-tested | Standalone continuous processing operation. No Task 26 orchestration or real EEG/EOG validation. |
| IMPRINT-23 blink ratio | Experimental implementation; calibration and independent validation open | Moving-window EOG peak-to-peak screening and category counts/ratios exist. Preliminary 100 ms window, 25 ms step and strict >100 µV threshold; channel derivation is intentionally unset until IMPRINT montage is confirmed. ERP CORE P3 raw data inspected for methodological context only; no IMPRINT ratios can be reported. |
| IMPRINT-24 blink countermeasure | Implemented with unresolved protocol configuration | Consumes Task 23 counts/proportions, verifies their consistency, constructs the Probe/Irrelevance 2×2 table, and integrates before the P300 statistic. Both strict >0.10 and Fisher significance are required for INCONCLUSIVE. Alpha and test alternative remain unset until specified by protocol; otherwise the participant result is withheld. |
| Blink/EOG synthesis | Not started | No blink or eye artifact generation. |
| Source-independent filtering / epoching / baseline / artifact processing | Partially implemented | Filtering, epoching, and baseline exist and pass targeted tests; artifact rejection remains unimplemented. |
| P300 measurement and participant recognition decision | Partially implemented | Task 24 is integrated at the recognition API; no full recording-to-decision pipeline exists. |
| Standalone bootstrap | Implemented and tested | Task 18 compares two amplitude groups with injected config/RNG; study-level evaluation and other countermeasure assessment remain unimplemented. |
| Reporting, CLI, end-to-end workflow | Not started | Package markers only. |

## 11. Known Limitations and Outstanding Issues

- Default config loads and config tests pass. The selected bootstrap behavior is `without_replacement`. One unrelated P300 generation test uses a source-text assertion that matches the word “evaluation” in an explanatory docstring.
- Earlier suite snapshot: 285 passed, 1 failed. The recognition/bootstrap focused suite passes (24 passed); bootstrap/config tests pass (42 passed). The remaining full-suite failure is an unrelated P300 source-text assertion.
- `data_preparation.py` references undefined measurement/event types; the recognition implementation is standalone and is not connected to it or the recording preprocessing stages.
- Imprint cannot yet perform its intended scientific CIT analysis end to end.
- Synthetic P300 uses an assumed positive Gaussian waveform and provisional amplitudes, width, latency, condition mapping, and spatial gains. It is a controlled test signal, not validated physiology. Blink artifacts, spatial covariance, channel coupling, and a full participant variability model are absent.
- The 48 seeded signal/noise/repetition conditions and 800-person design shown in the user-provided study graphic are not implemented; this task maps five participant truth categories to response profiles and does not define that separate design grid.
- `[synthetic].duration_s` remains the standalone no-schedule duration (10 seconds by default); it does not constrain event-scheduled experiments. Approximate session minutes remain informational. Full cohort orchestration now creates schedules before signal generation.
- The inter-picture interval is interpreted by the implemented scheduler as onset-to-onset. The Gaussian has explicit four-SD post-peak support and latency jitter is clipped at three SD; these finite-support choices make full-window allocation possible but remain simulation assumptions.
- Known condition-label leakage through string IDs/metadata is now rejected by shared core validation, including source IDs, scheduled IDs, event IDs, channel names, and metadata string values. The standalone recognition API accepts only derived amplitudes and quality state, not truth; future integration must verify the full decision path preserves the boundary. Arbitrary encodings or aliases that do not contain a known condition token cannot be inferred by this validator.
- Eye-channel labels are generic placeholders; physical channel/device names are undecided.
- Task 23 uses one experimental rule across categories. Its 100 ms window, 25 ms step, >100 µV threshold, 0–picture-duration interval and calibration policy are preliminary, not validated for IMPRINT. Available config and the downloaded architecture document do not specify an acquisition montage, physical EOG names, units beyond the package's volts contract, or polarity. A derivation using a BRAIN reference must screen the pre-Task-22-regression Recording. ERP CORE participant settings are not universal defaults. Independent validation requires real IMPRINT CIT EOG and trusted trial-level blink labels or reviewable segments for blinded annotation.
- Task 24 alpha and test direction remain unresolved (`fisher_significance_level = None`, `fisher_test_alternative = None`). If the difference exceeds threshold while either is unset, the result is `CONFIGURATION_UNRESOLVED`; the participant workflow returns no recognition decision. The scientific protocol must specify alpha and one of `greater`, `less`, or `two-sided`.
- Some configured analysis values are prospective. Bootstrap policy is `without_replacement`; Fisher-test significance level remains unspecified.
- `Recording` makes its array read-only but cannot prevent mutation through an external writable alias; callers must follow its ownership contract.
- The Imprint README documents `without_replacement` as the chosen method; keep that decision synchronized with the TOML and tests.
- Synthetic generator validation covers background signals and the provisional P300 model, schedules, source/Recording contracts, and evaluation truth separation. Task 22 has controlled regression fixtures. Blink simulation and participant pipeline integration remain open.

## 12. Next Development Tasks

These are known missing responsibilities, not an invented priority order:

| Objective | Relevant modules / reuse | Dependencies and constraints |
|---|---|---|
| Calibrate and validate Task 23 blink ratios | `processing/blink_detection.py`, `analysis/blink.py`, actual IMPRINT recordings | Confirm EOG montage/reference/polarity, preprocessing and event timing; obtain blinded reference annotations; estimate parameters with a shared Probe/Irrelevance rule. ERP CORE P3 is methodological context only. |
| Finalize Task 24 statistical policy and participant pipeline use | `analysis/blink_countermeasure.py`, `BlinkCorrectionSettings`, scientific protocol | Confirm authoritative Fisher alpha and alternative; set them from protocol. Build the future recording-to-decision orchestrator around the tested Task 22/23/24 APIs. |
| Add blink and eye-artifact model | `data/synthetic/components.py`, `SyntheticSettings`, `StimulusEvent` | Requires decisions on timing/amplitudes and eye-channel behavior; maintain volts and deterministic seeds. |
| Define the 48-level signal/noise/repetition study grid | synthetic config, evaluation orchestration, `ParticipantCohort` | Keep the factor matrix separate from the five truth categories; record simulation profiles and participant assignment reproducibly. |
| Replace brittle P300 source-text assertion | `tests/test_synthetic_p300.py` | Assert actual import/parameter boundaries instead of rejecting any source mention of evaluation. |
| Implement artifact handling and analysis integration | `processing/`, `analysis/`, existing settings and `Recording` | Connect the existing processing/P300 stages; validate rejection accounting and participant decisions. |
| Build the participant analysis pipeline (Task 26) | `analysis/data_preparation.py`, processing modules, `analysis/p300.py`, `analysis/recognition.py` | Connect filtering, epoching, baseline and artifact rejection; consume the quality result from Task 30 and pass its boolean gate plus P300 measurements into the tested recognition API; verify the pipeline never receives condition truth. Stimulus identity now flows through the event and measurement contracts for Irrelevance grouping. |
| Implement study-level evaluation metrics | `evaluation/`, `ParticipantCohort`, future decision outputs | Reuse `ground_truth_for_recording`; analysis code must not receive condition truth. |
| Implement ERP Core adapter and recording-quality assessment (Task 30) | `data/erp_core/`, `DataSource`, `Recording`, local quality-learning proposal | Requires actual data format/licensing/source details and mappings. During this task, define blind quality labels/rubric, implement quality features and a participant-grouped validated model, and emit an auditable quality decision for Task 26. Do not train from participant conditions or recognition outcomes. |
| Implement reports and orchestration | `reporting/`, `cli/`, reproducibility/report settings | Must serialize effective config/provenance and connect completed stages. |

## 13. Testing and Verification

- 2026-12-07: Coordinated Task 22–24 pass verified raw-EOG provenance through regression, checked Task 23 count/proportion consistency in Task 24, made Fisher alpha and alternative explicit, and integrated the gate before P300 recognition. Focused Tasks 22–24/config tests: **93 passed**. Full suite: **327 passed, 1 existing unrelated synthetic-P300 source-text assertion failed**. `git diff --check` passed.
- 2026-12-07: Final Task 23 review corrected edge handling to classify only the configured stimulus test interval, added integer-signal overflow and derived non-finite guards, and added focused regressions. Focused Task 23, Task 22 regression, and config suite: **74 passed**. Full Imprint suite: **316 passed, 1 failed** on the existing unrelated synthetic-P300 source-text assertion. No IMPRINT CIT recordings or independent blink labels were found; detector settings remain preliminary.
- 2026-12-07: Task 23 acceptance review fixed recording-boundary accounting and verified signed difference. Initial Task 24 evaluation now consumes Task 23 counts, constructs the 2×2 table, and computes a directional Fisher p-value; it withholds an alpha-dependent decision when alpha is unset. Source/config and user-folder searches found no IMPRINT montage, CIT recordings, or blink reference labels. The downloaded architecture description leaves physical acquisition for later; the separate P300-speller sample is an Emotiv flash-spelling dataset, not IMPRINT CIT. Focused suite: **79 passed**. Full suite: **313 passed, 1 failed** on the existing synthetic-P300 source-text assertion. ERP CORE and P300-speller datasets are not IMPRINT CIT validation data.
- 2026-12-05: Task 22, Task 23 adjustment, config and P300 tests: 73 passed. Full suite: 285 passed, 1 known synthetic-generator docstring assertion failed, 0 skipped. At that point Task 23 proportion denominator and missing-trial eligibility policy remained undecided.

- Task 22 on this branch: 11 focused tests passed. Full suite: 272 passed, 1 failed, 0 skipped. Configured repository Pyright run: 63 errors, all outside the two Task 22 files, 0 warnings. The failure is the known generator docstring assertion. The standalone Task 18/19 test files referenced in earlier snapshots are absent here.

- Test framework: pytest. Tests cover filtering, epoching, baseline, P300 measurement, and schedule duration; default config loads after the Task 17 fix.
- Packaging config in `imprint/pyproject.toml`: pytest `testpaths = ["tests"]`, `pythonpath = ["src"]`.
- Documented commands from `imprint/`: `python -m pip install -e ".[test]"` and `python -m pytest`.
- Existing tests cover config parsing/validation, Recording contracts, source behavior, synthetic signal properties/reproducibility, participant truth, and event scheduling. IMPRINT-12 adds integrated checks for recording contracts, and the P300 tests verify event-aligned Gaussian behavior, configurable waveform/channel settings, explicit source composition, condition-profile relationships over repeated trials, participant and stream reproducibility, and the production/evaluation truth boundary.
- Focused P300 generation/config command from `imprint/`: `pipenv run pytest -q tests/test_config.py tests/test_synthetic_p300.py` — **37 passed** in the earlier verified snapshot; this does not cover the newer `analysis/p300.py` measurement tests.
- Earlier full suite from `imprint/`: `pipenv run pytest -q` — **285 passed, 1 failed** on the unrelated P300 source-text assertion. Recognition/bootstrap suite: `pipenv run pytest -q tests/test_recognition.py tests/test_bootstrap.py` — **24 passed**. Bootstrap/config suite: `pipenv run pytest -q tests/test_bootstrap.py tests/test_config.py` — **42 passed**. Focused recording/filtering/epoching/baseline/P300 suite: **87 passed**.
- Task 10 boundary suite (`test_recording.py`, `test_sources.py`, `test_synthetic_events.py`, `test_synthetic_recording_contract.py`, `test_synthetic_p300.py`): **101 passed, 1 failed** on the brittle source-text assertion. The condition-label rejection and no-truth-field assertions pass. Integration-level truth isolation is assigned to Task 33 after Task 26 builds the analysis pipeline.
- Physical hardware, acquisition timing, and external ERP Core integration are untested/not available in this package.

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
| 2026-12-04 | Implemented Task 22 standalone same-session EOG calibration and correction. Added synthetic recovery, P300 preservation, correlated-neural loss and input/identity checks. Participant pipeline and real-data validation remain open. | `processing/eog_regression.py`, `tests/test_eog_regression.py`, task audit, this file | Focused 11 passed. Full suite 272 passed, 1 known docstring assertion failed, 0 skipped. |
| 2026-12-05 | Fixed session identity comparison and numerical centering in Task 22. Implemented the event-linked category adjustment portion of Task 23. Blink measurement, counting and proportion definitions remain outstanding. | `processing/eog_regression.py`, `analysis/blink.py`, corresponding tests, audit and this file | Focused 73 passed. Full suite 285 passed, 1 pre-existing failure. |
| 2026-12-05 | Clarified that Task 23 produces event-linked EOG waveforms or adjusted supplied values. Documented the required blink-positive criterion, numerator, denominator and trial eligibility. Extended waveform tests across all categories and both adjustment settings, including EOG availability. Task 23 remains PARTIAL. | Imprint README, `analysis/blink.py`, `tests/test_blink.py`, this file | Focused 86 passed. Full suite 288 passed, 1 known synthetic-P300 docstring assertion failed, 0 skipped. |
| 2026-12-07 | Implemented experimental Task 23 moving-window EOG PTP screening, explicit montage configuration, per-category positive/negative/unusable/eligible counts and ratios, and Probe–Irrelevance difference reporting. Inspected local ERP CORE P3 recordings and documented their methodological limits; no IMPRINT recording or independent blink labels were found. | `processing/blink_detection.py`, `analysis/blink.py`, config, tests, README, `imprint/reviews/TASK_23_ERP_CORE_INSPECTION.md`, audit and this file | Focused Task 23/22/config tests: 69 passed at implementation; subsequent Task 23 acceptance review: 71 passed. Full Imprint suite at review: 305 passed, 1 existing source-text assertion failed. Detector settings remain preliminary and no real-data validation is claimed. |
| 2026-12-07 | Re-searched local requirements and data locations; confirmed the acquisition config still has no physical EOG mapping and project config has no authoritative Fisher alpha. Implemented the initial Task 24 Fisher countermeasure gate over Task 23 results, with explicit missing-alpha and insufficient-data statuses; documented that both Fisher alpha and test alternative remain unset pending protocol confirmation. | `analysis/blink_countermeasure.py`, `tests/test_blink_countermeasure.py`, Task 23 tests/docs, task audit, this file | Focused Task 23/24, Task 22 and config suite: **79 passed**. Full Imprint suite: **313 passed, 1 failed** on the existing synthetic-P300 source-text assertion. No IMPRINT data or reference labels were found. |

| 2026-12-07 | Final Task 23 implementation audit corrected stimulus-interval boundary handling and protected peak-to-peak calculation from integer overflow/non-finite results. Clarified acquisition evidence gaps, raw-EOG input requirements, and real-data validation needs. | `processing/blink_detection.py`, `analysis/blink.py`, `tests/test_blink_detection.py`, Imprint README, task audit, this file | Focused Task 23, Task 22 regression and config suite: **74 passed**. Full suite: **316 passed, 1 unrelated failure** on the existing synthetic-P300 source-text assertion. |

| 2026-12-07 | Coordinated Tasks 22–24 for submission: added Task 22/23 EOG provenance regression, made Fisher alpha and alternative explicit, hardened Task 24 against inconsistent Task 23 summaries, and integrated the Task 24 gate before the P300 statistic. Updated API/docs and tests. | `tests/test_eog_regression.py`, `analysis/blink_countermeasure.py`, `analysis/recognition.py`, `analysis/results.py`, config, tests, README, task audit and this file | Focused Tasks 22–24/config: **93 passed**. Full suite: **327 passed, 1 unrelated failure**. |

## Task 23 recording discovery (2026-12-07)

The workspace/project/Git-history search found no actual IMPRINT EEG/EOG recording; `imprint/reviews/TASK_23_DATA_DISCOVERY.md` records that scoped search. Separately, the user-provided ERP CORE v1.1.1 local download at `C:\Users\Jasmine\Downloads\nm000132_v1.1.1` was inspected read-only for method context and is documented in `imprint/reviews/TASK_23_ERP_CORE_INSPECTION.md`. It contains 40 raw P3 participant recordings, not IMPRINT CIT data. All 40 raw EEGLAB P3 headers load; none has a nonempty saved rejection array. No blink reference labels or processed derivatives are present in the local download. Consequently this does not calibrate or validate the detector, and no IMPRINT ratios are supported.
