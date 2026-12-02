# Imprint Project Progress

**Scope:** This document records the Imprint sub-project in `imprint/` only. The separate legacy EEG research workflow at repository root is intentionally outside this audit. Source code is authoritative; the Imprint README, task audit, and configuration comments are supporting evidence, not proof that planned algorithms exist.

**Last inspected:** 2026-12-02 at commit `2e326d5`. The full Imprint test suite currently fails during collection because the default TOML contains sections the loader rejects. See the fresh [38-task audit](</Users/ziadelsisi/Hello World/Projects/Graduation Project /eeg-p300-recognition-assessment/imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md>).

## 1. Project Overview

Imprint is a Python package for a P300 Concealed Information Test (CIT) research workflow. The intended workflow is to obtain continuous EEG, filter and epoch it, reject artifacts, measure P300 responses, make participant-level decisions, and evaluate those decisions against separately stored participant condition truth.

**Current phase:** core recording contracts, synthetic background/P300 code, event schedules, evaluation-only participant conditions, and a filtering implementation exist. Default config loading is broken, filtering tests cannot collect, and the analysis modules are unverified prototypes with broken imports/missing types. No end-to-end CIT recognition result can currently be produced by Imprint.

**Technologies:** Python 3.11+, NumPy, TOML (`tomllib`), setuptools; pytest is an optional test dependency. Runtime package metadata declares NumPy only. The configured synthetic generator uses NumPy. No MNE/MOABB adapter or hardware integration exists in Imprint.

**Implemented flow:**

```mermaid
flowchart LR
  T[configs/default.toml] --> L[config.load_config]
  L --> C[ImprintConfig: currently blocked]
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
| Configuration | `imprint/src/imprint/config/` and `imprint/configs/default.toml`; explicit TOML parser creates frozen setting dataclasses. | TOML path and optional nested overrides → `ImprintConfig`; can serialize effective settings. | Used by synthetic generation and intended analysis. | **Blocked:** default TOML has two sections absent from loader's allowed sections; loader calls `load_config()` during import. |
| Core contracts | `imprint/src/imprint/core/`; `Recording`, `StimulusEvent`, `ChannelInfo`, `DataSource`, and observable-text validation. | Array, sampling rate, channel metadata, event tuple, descriptive metadata → validated recording; label-coded text is rejected from analysis-facing identifiers and metadata. | Synthetic source implements `DataSource`; future sources and processing modules use these contracts. | Implemented baseline. |
| Synthetic EEG | `imprint/src/imprint/data/synthetic/`; background components, P300 component, composition, adapter. | Config plus optional events and numeric response profile → continuous signal `(channels, samples)` in volts; source wraps it in `Recording`. | Uses NumPy and central config. P300 is opt-in and provisional; the generator receives no participant condition. | Implemented signal model; not physiologically validated. |
| Synthetic participant identity and schedule | `data/synthetic/events.py`, `schedule.py`. | Opaque participant ID plus schedule settings → event records without condition data. | Schedule uses config and core event contract only. | Implemented. |
| Evaluation truth | `evaluation/ground_truth.py`. | Participant IDs and exact condition counts → separately serializable cohort; recording ID + cohort → evaluation condition. | Evaluation package depends on the shared `Recording` contract for lookup. No production module depends on it. | Implemented boundary; study-level metrics remain future work. |
| EEG processing | `processing/filtering.py`. | `Recording` plus validated filter settings → filtered `Recording`. | Zero-phase Butterworth SOS filter; dedicated tests exist. | Filtering code exists but test import is blocked by configuration failure; epoching, baseline, and artifact rejection are absent. |
| Participant analysis | `analysis/bootstrap.py`, `data_preparation.py`, `recognition.py`, `results.py`. | Intended to convert measurements into checks and decisions. | Prototype bootstrap/decision code and result dataclasses. | Not operational: broken import paths, undefined measurement/event types, module-level config, and no tests or pipeline integration. |
| Reporting and CLI | `reporting/`, `cli/`. | Intended reports and commands. | No substantive implementation found. | Not implemented. |
| Future ERP Core source | `data/erp_core/`. | Intended external data adapter. | No adapter implementation found. | Not implemented. |

Boundary: `core/identifiers.py` rejects known condition labels from observable text. This is applied to channel names, event participant/trial/block IDs, metadata keys and string values, synthetic participant/recording IDs, and scheduled participant IDs. `ParticipantCondition`, `Participant`, and `ParticipantCohort` remain in `evaluation/ground_truth.py`; production source and schedule APIs accept no truth object. Evaluation joins truth to a Recording by its validated `participant_id`. There is no analysis/decision engine yet, so end-to-end enforcement in a real decision path remains unverified.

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
│   ├── processing/                   Butterworth filtering implementation; no epoching/baseline/rejection
│   ├── analysis/                     Bootstrap/recognition prototypes; broken imports and no tests
│   ├── evaluation/                   Ground truth and simulation-only response-profile orchestration
│   ├── reporting/                    Empty package placeholder
│   └── cli/                          Empty package placeholder
└── tests/                            Configuration, recording, source, signal, schedule, and integrated synthetic contract tests
```

`cli`, `reporting`, and `data/erp_core` contain only package markers. `processing/filtering.py` implements a filter but cannot currently be imported through the config package. `analysis/` contains partial prototypes; bootstrap/recognition imports point to a nonexistent package path and data preparation has undefined types. `evaluation/` has ground-truth storage and synthetic generation, but no study-level metrics. Root `AGENTS.md` defines the cross-tool maintenance protocol for this Imprint memory.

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

- `processing/filtering.py` implements a zero-phase Butterworth band-pass filter using SciPy SOS routines, with optional channel selection and output `Recording` reconstruction. The default order is provisional (4) because the config leaves filter order unset. Its tests exist but cannot currently collect because importing `imprint.config.settings` triggers the broken default config load.
- `analysis/results.py` defines result/check dataclasses and imports on its own. `analysis/bootstrap.py` contains an equal-count resampling prototype, and `analysis/recognition.py` contains Probe/Irrelevance, Target attention, and per-Irrelevance comparison prototypes. Both use invalid `imprint.src.imprint...` imports and import-time config globals. They have no tests. `analysis/data_preparation.py` cannot import because `P300MeasurementSet` is undefined; it also references undefined `EventType`.
- These files do not form an executable analysis workflow. There is no epoching, baseline correction, rejection, P300 extraction, or pipeline that calls filtering, prepares measurements, and returns a participant result.

### 4.4 Evaluation-only ground truth — `imprint/src/imprint/evaluation/ground_truth.py`

- `ParticipantCondition` represents five distinct conditions: `KNOWING` (legacy serialized value `KNOWS`), `INNOCENT` (legacy serialized value `DOES_NOT_KNOW`), `COUNTERMEASURES`, `INATTENTIVE`, and `DELIBERATE_PROBE_BLINKERS`. `KNOWS` and `DOES_NOT_KNOW` remain enum aliases for source compatibility. Participant IDs containing a full known condition token are rejected.
- Frozen `Participant` and `ParticipantCohort` store condition truth. Cohorts preserve the existing versioned JSON schema `imprint.synthetic-participant-conditions.v1`; old two-condition values remain readable.
- `assign_participant_conditions()` provides exact-count seeded assignments. `ParticipantCohort.condition_for(participant_id)` retrieves truth in evaluation code. `ground_truth_for_recording(recording, cohort)` joins using `recording.metadata["participant_id"]`, raising on missing/unknown IDs.
- There is intentionally no combined object passed into production. A caller retains the cohort in the evaluation layer and passes individual `Recording` objects into production. The synthetic source's return remains `Recording` only.

### 4.4 Placeholder packages

`data/erp_core`, `reporting`, and `cli` contain only package initializers. `processing/filtering.py` implements a filter but cannot currently be imported through the broken config package. `analysis/` contains bootstrap and recognition prototypes with invalid imports, plus a data-preparation module with undefined types. There is no usable epoching, baseline correction, artifact rejection, P300 measurement, participant pipeline, study-level metrics, blink correction, report generation, CLI, or end-to-end orchestration.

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
| `StimulusEvent(participant_id, trial_id, block_id, label, onset_time_s, sample_index)` | `core/events.py` | identity, `EventLabel`, time, index → frozen event | Event record; condition is intentionally absent. Used by schedule and Recording. |
| `generate_base_recording(cfg)` | `data/synthetic/generator.py` | settings/config → `ndarray` zeros `(channels,samples)` | Allocates float64 signal in volts. |
| `generate_components(cfg, *, seed=None, participant_id=None)` | `data/synthetic/generator.py` | settings/config and optional run identity → `dict[str, ndarray]` | Builds four independently seeded background components from stable named streams. |
| `generate_recording(cfg=None, *, seed=None, participant_id=None, duration_s=None)` | `data/synthetic/generator.py` | optional settings/config, run identity, and explicit duration → `ndarray` | Explicit durations use `ceil(duration_s * sampling_rate)`; omitted duration preserves the standalone configured sample count. |
| `generate_recording(..., events=(), channels=None, p300_profile=None)` | `data/synthetic/generator.py` | config plus optional event/channel/profile values → `ndarray` | Adds P300 only with an explicit label-free profile; scheduled source generation passes the schedule-derived duration. |
| `P300ResponseProfile`, `generate_p300_component(...)` | `data/synthetic/p300.py` | numeric response amplitudes, settings, events, named channels, explicit Generator → volts array | Generates event-locked Gaussian pulses from event sample indices, applies per-name gains, selects countermeasure-associated Irrelevance trials, and adds trial variation. No condition/cohort dependency. |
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

To add a setting, update `configs/default.toml`, its typed dataclass in `src/imprint/config/settings.py`, the explicit parser in `src/imprint/config/loader.py`, relevant cross-field validation, tests, and any actual consumer. Inject the validated `ImprintConfig`; do not introduce secondary config reads. Label values as approved, existing/provisional, inferred, or unresolved in TOML comments as appropriate.

Known documented config mismatch: top-level repository `README.md` says Imprint has `default.yaml`, while the actual Imprint README, loader, package data, and file tree use `configs/default.toml`. That top-level README is outside this task's Imprint-only edit scope.

## 8. Architectural Decisions and Constraints

| Decision / constraint | Reason or evidence | Consequence / affected modules |
|---|---|---|
| Canonical continuous data is volts and `(channels, samples)`. | `Recording` contract and generator conversions. | All sources/consumers must conform; `core/recording.py`, synthetic components/source. |
| Share `Recording`, `StimulusEvent`, and `DataSource` contracts across sources. | Core module implementation and Imprint README. | Future ERP Core/hardware adapters should implement `_load()` and return Recording. |
| Load defaults centrally and inject immutable typed config. | Loader, frozen settings, package README. | Add settings through TOML, parser, typed model, validation; consumers should not read files independently. |
| Condition truth is defined in the evaluation package and stored separately from recordings/events. | `evaluation/ground_truth.py`, shared observable-text validation, source return type, and ID-only schedule API. | Known condition labels are rejected from observable IDs, channels, event identifiers, and metadata. The future decision engine cannot yet be audited because it is not implemented. |
| Schedule generation accepts only an opaque participant ID. | Prevents passing truth-bearing `Participant` objects into observable event construction. | `generate_event_schedule` API now takes `participant_id: str`; callers must pass IDs. |
| Ground-truth types are imported from the evaluation package. | Keeps canonical condition/cohort definitions outside synthetic generation modules. | Previous `imprint.data.synthetic.participant` and top-level synthetic truth exports were removed; import from `imprint.evaluation.ground_truth` or `imprint.evaluation`. |
| Zero-copy Recording array is marked read-only. | Current implementation/docs. | Caller must not mutate backing array through aliases after handoff. |
| Synthetic P300 is opt-in and provisional. | `p300.py`, `SyntheticP300Settings`, and evaluation-only orchestration. | Gaussian pulses create controlled event-related test responses; this is not a validated physiological model or complete CIT simulation. |
| Generic eye names are semantic placeholders. | Source comments and TOML/README. | Hardware channel names remain unresolved; don't treat placeholders as acquisition inputs. |

## 9. Completed Tasks

The latest 38-task audit is `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md` (2026-12-02). Ten tasks had previously been completed (01–07, 09, 11, 12); the current revision regresses Task 03, leaving nine DONE, one REGRESSED, ten PARTIAL, seventeen NOT DONE, and Task 29 NOT VERIFIED. The config regression blocks current imports and tests, but it does not retroactively make Tasks 06, 07, 09, 11, and 12 incomplete. Analysis prototypes are not counted as completed features because they are not importable or tested.

## 10. Current Development Status

| Component / task | Status | Evidence-based implementation summary |
|---|---|---|
| Typed config and TOML loader | Partially implemented; currently broken | Typed dataclasses and parser exist, but default TOML sections are rejected and an import-time config load breaks `imprint.config`. |
| Recording, event, data source contracts | Implemented | Validated models and adapter boundary exist. |
| Synthetic background components | Implemented, limited model | Noise, alpha, line interference, drift in volts with deterministic participant-scoped named streams; source metadata persists seed/config provenance. Spatial physiology is not modeled; the event-related P300 is a separate optional component. |
| Synthetic P300 component | Implemented, provisional and opt-in | Gaussian pulses align to supplied event sample indices; evaluation orchestration maps five conditions to numeric profiles; trial variation and name-based channel gains use a dedicated stream. This is not physiologically validated. |
| IMPRINT-11 reproducibility | Implemented in source; current verification blocked | Stable per-participant streams cover background, schedules, and P300; config import failure prevents current regression suite from collecting. |
| IMPRINT-12 synthetic generator tests | Tests present; current suite blocked | Contract and 480-event schedule-duration tests exist; current config mismatch causes seven collection errors in the full run. |
| IMPRINT-10 ground-truth isolation | Partially implemented | Truth types live under evaluation; five conditions; recording join by ID; known label strings are rejected from observable source IDs, events, channel names, and metadata. No decision engine exists to verify full-path isolation. |
| Synthetic participant assignment | Implemented | Evaluation-only versioned truth record and exact seeded assignment across five conditions. |
| Synthetic stimulus event schedule | Implemented | Seeded label ordering, timing, sample conversion, block IDs; accepts ID only. |
| EEG filtering | Implemented but currently unverified | Butterworth SOS zero-phase filter and tests exist; config import issue blocks test collection. |
| Epoching, baseline, artifact rejection | Not started | No algorithms found. |
| P300 measurement and participant recognition | Prototype only | Measurement prep is unimportable; bootstrap/recognition imports are broken; no tests or connected pipeline. |
| ERP Core and hardware sources | Not started | ERP Core package marker only; no adapter. |
| Blink/EOG synthesis | Not started | No blink or eye artifact generation. |
| Source-independent filtering / epoching / baseline / artifact processing | Not started | Processing package has no algorithm. |
| P300 measurement and participant recognition decision | Not started | Analysis package has no algorithm. |
| Bootstrap, study evaluation, countermeasure assessment | Not started | Evaluation package has no algorithm. |
| Reporting, CLI, end-to-end workflow | Not started | Package markers only. |

## 11. Known Limitations and Outstanding Issues

- Current default config is not loadable: the loader rejects two sections present in `default.toml`; its module-level load also prevents importing package configuration APIs.
- The full Imprint test suite currently aborts at collection. The latest run produced seven collection errors; the isolated Recording tests still pass (32 passed).
- Bootstrap and recognition modules import from nonexistent `imprint.src.imprint...` paths; `data_preparation.py` raises `NameError` because its measurement type is undefined. The filter's tests are blocked by the config import error.
- Imprint cannot yet perform its intended scientific CIT analysis end to end.
- Synthetic P300 uses an assumed positive Gaussian waveform and provisional amplitudes, width, latency, condition mapping, and spatial gains. It is a controlled test signal, not validated physiology. Blink artifacts, spatial covariance, channel coupling, and a full participant variability model are absent.
- The 48 seeded signal/noise/repetition conditions and 800-person design shown in the user-provided study graphic are not implemented; this task maps five participant truth categories to response profiles and does not define that separate design grid.
- `[synthetic].duration_s` remains the standalone no-schedule duration (10 seconds by default); it does not constrain event-scheduled experiments. Approximate session minutes remain informational. Full cohort orchestration now creates schedules before signal generation.
- The inter-picture interval is interpreted by the implemented scheduler as onset-to-onset. The Gaussian has explicit four-SD post-peak support and latency jitter is clipped at three SD; these finite-support choices make full-window allocation possible but remain simulation assumptions.
- Known condition-label leakage through string IDs/metadata is now rejected by shared core validation, including source IDs, scheduled IDs, event IDs, channel names, and metadata string values. No analysis/decision engine exists yet; future work must pass only `Recording`/derived observable measurements and verify the complete decision path. Arbitrary encodings or aliases that do not contain a known condition token cannot be inferred by this validator.
- Eye-channel labels are generic placeholders; physical channel/device names are undecided.
- Some configured analysis values are prospective; resampling policy, Fisher-test significance level, and other unresolved choices are explicitly left unspecified in TOML.
- `Recording` makes its array read-only but cannot prevent mutation through an external writable alias; callers must follow its ownership contract.
- The Imprint README is stale: it says filtering is not implemented, though a filter implementation/test file now exists; it should also describe the current config/import blocker.
- Synthetic generator validation covers background signals and the provisional P300 model, schedules, source/Recording contracts, and evaluation truth separation. No blink/EOG path or processing/decision pipeline exists.

## 12. Next Development Tasks

These are known missing responsibilities, not an invented priority order:

| Objective | Relevant modules / reuse | Dependencies and constraints |
|---|---|---|
| Add blink and eye-artifact model | `data/synthetic/components.py`, `SyntheticSettings`, `StimulusEvent` | Requires decisions on timing/amplitudes and eye-channel behavior; maintain volts and deterministic seeds. |
| Define the 48-level signal/noise/repetition study grid | synthetic config, evaluation orchestration, `ParticipantCohort` | Keep the factor matrix separate from the five truth categories; record simulation profiles and participant assignment reproducibly. |
| Repair config loading | `config/loader.py`, `config/settings.py`, `configs/default.toml` | Handle both configured evaluation sections and remove import-time config creation; re-enable package/test imports. |
| Make current filtering usable | `processing/filtering.py`, `tests/test_filtering.py` | Run its tests after config is repaired; decide and document filter order. |
| Implement epoching, baseline, artifact handling, and P300 measurement | `processing/`, `analysis/`, existing settings and `Recording` | Validate boundaries, units, event alignment, and rejection accounting; define/import the actual measurement contract. |
| Repair and test participant analysis prototypes | `analysis/bootstrap.py`, `recognition.py`, `results.py` | Fix imports, inject settings, test equal counts, recognition/attention thresholds, and INCONCLUSIVE rules; connect only after upstream measurements exist. |
| Implement study-level evaluation metrics | `evaluation/`, `ParticipantCohort`, future decision outputs | Reuse `ground_truth_for_recording`; analysis code must not receive condition truth. |
| Implement ERP Core adapter | `data/erp_core/`, `DataSource`, `Recording` | Requires actual data format/licensing/source details and mappings. |
| Implement reports and orchestration | `reporting/`, `cli/`, reproducibility/report settings | Must serialize effective config/provenance and connect completed stages. |

## 13. Testing and Verification

- Test framework: pytest. Tests include `tests/test_filtering.py` and `tests/test_schedule_duration.py`, but tests that import `imprint.config` currently fail during collection due to TOML/loader mismatch.
- Packaging config in `imprint/pyproject.toml`: pytest `testpaths = ["tests"]`, `pythonpath = ["src"]`.
- Documented commands from `imprint/`: `python -m pip install -e ".[test]"` and `python -m pytest`.
- Existing tests cover config parsing/validation, Recording contracts, source behavior, synthetic signal properties/reproducibility, participant truth, and event scheduling. IMPRINT-12 adds integrated checks for recording contracts, and the P300 tests verify event-aligned Gaussian behavior, configurable waveform/channel settings, explicit source composition, condition-profile relationships over repeated trials, participant and stream reproducibility, and the production/evaluation truth boundary.
- Focused P300/config command from `imprint/`: `pipenv run pytest -q tests/test_config.py tests/test_synthetic_p300.py` — **37 passed**.
- Current full suite command from `imprint/`: `pipenv run pytest -q` — **failed during collection with 7 errors** on 2026-12-02. `pipenv run pytest -q tests/test_recording.py` passes: **32 passed**. The filtering test file fails collection on the same config error. Prior 205-pass result applies to the 2026-12-01 checkout only.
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
| 2026-12-02 | Re-audited all 38 Imprint tasks against current source and revision history. Preserved prior completion of Tasks 01–07, 09, 11, and 12; marked Task 03 REGRESSED because the latest config additions are not accepted by its loader. Recorded new filtering/analysis implementation status and current import/test failures. | `imprint/IMPRINT_38_TASK_PROGRESS_AUDIT.md`, `PROJECT_PROGRESS.md`, `imprint/README.md` | Full suite: 7 collection errors. Targeted Recording tests: 32 passed. Filtering tests fail collection; bootstrap and data-preparation import smoke checks fail as documented in the audit. |

