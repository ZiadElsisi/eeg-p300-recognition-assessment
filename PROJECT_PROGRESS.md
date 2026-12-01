# Imprint Project Progress

**Scope:** This document records the Imprint sub-project in `imprint/` only. The separate legacy EEG research workflow at repository root is intentionally outside this audit. Source code is authoritative; the Imprint README, task audit, and configuration comments are supporting evidence, not proof that planned algorithms exist.

**Last inspected:** 2026-12-02. Source now includes filtering and analysis modules beyond the 2026-12-01 baseline, plus Task 17 P300 measurement. Where this document's original status tables disagree, current source is authoritative.

## 1. Project Overview

Imprint is a Python package for a P300 Concealed Information Test (CIT) research workflow. The intended workflow is to obtain continuous EEG, filter and epoch it, reject artifacts, measure P300 responses, make participant-level decisions, and evaluate those decisions against separately stored participant condition truth.

**Current phase:** foundational contracts, typed configuration, synthetic background EEG, participant condition assignment, event scheduling, continuous filtering, analysis scaffolding, and deterministic P300 measurement exist. Epoch extraction/baseline/artifact processing and a coherent end-to-end CIT run remain incomplete.

**Technologies:** Python 3.11+, NumPy, SciPy, TOML (`tomllib`), setuptools; pytest is an optional test dependency. SciPy is used by the filtering module. No MNE/MOABB adapter or hardware integration exists in Imprint.

**Implemented flow:**

```mermaid
flowchart LR
  T[configs/default.toml] --> L[config.load_config]
  L --> C[Immutable ImprintConfig]
  C --> S[SyntheticDataSource]
  S --> G[Background signal generator]
  G --> R[Validated Recording]
  P[ParticipantCohort truth] -. kept separate .-> E[Future study evaluation]
  Q[Participant] --> Sch[Event schedule]
  Sch --> Ev[StimulusEvent values]
  Ev --> S
  R --> F[Future processing, analysis, reporting]
```

Configuration, synthetic source/generator, shared contracts, event/participant scheduling, continuous filtering, and P300 measurement exist. Epoch extraction and end-to-end analysis/evaluation/reporting are still future responsibilities.

## 2. Current Architecture

| Component | Responsibility and location | Receives / produces | Dependencies and consumers | State |
|---|---|---|---|---|
| Configuration | `imprint/src/imprint/config/` and `imprint/configs/default.toml`; explicit TOML parser creates frozen setting dataclasses. | TOML path and optional nested overrides → `ImprintConfig`; can serialize effective settings. | Used by the synthetic generator, data source, and schedule. | Implemented. |
| Core contracts | `imprint/src/imprint/core/`; `Recording`, `StimulusEvent`, `ChannelInfo`, `DataSource`. | Array, sampling rate, channel metadata, event tuple, descriptive metadata → validated recording. | Synthetic source implements `DataSource`; future source and processing modules should use these models. | Implemented baseline. |
| Synthetic background data | `imprint/src/imprint/data/synthetic/`; component functions, composition, adapter. | Synthetic settings → continuous signal `(channels, samples)` in volts; source wraps it in `Recording`. | Uses NumPy and central config. Does not create CIT response waveforms or truth. | Implemented as background-only model. |
| Synthetic participants and schedule | `participant.py`, `events.py`, `schedule.py`. | IDs, exact condition counts, seed → separate cohort truth; participant and trial counts/timing → event records. | Schedule uses config, participant, and core event contract. | Implemented for assignment and schedule generation. |
| Processing and analysis | `processing/`, `analysis/`. | Filtering consumes continuous recordings; P300 consumes a structural processed-epoch input. | Filtering and analysis modules exist; no epoch extraction producer/model exists. | Partial. |
| Evaluation, reporting, orchestration | `evaluation/`, `reporting/`, `cli/`. | Intended downstream consumers. | Package markers only. | Not implemented. |
| Future ERP Core source | `data/erp_core/`. | Intended external data adapter. | No adapter implementation found. | Not implemented. |

Boundary: recording metadata rejects known evaluation-only field names recursively, and participant truth is serialized separately by `ParticipantCohort`. There is not yet an implemented participant-analysis/evaluation pipeline to enforce isolation end to end.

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
│   ├── core/                         Recording, event, and source contracts
│   ├── data/synthetic/               Background EEG, participant truth, schedules, source
│   ├── data/erp_core/                Empty adapter package placeholder
│   ├── processing/                   Empty package placeholder
│   ├── analysis/                     Empty package placeholder
│   ├── evaluation/                   Empty package placeholder
│   ├── reporting/                    Empty package placeholder
│   └── cli/                          Empty package placeholder
└── tests/                            Configuration, recording, source, signal, and schedule tests
```

`imprint/src/imprint/{analysis,cli,evaluation,processing,reporting}/__init__.py` and `data/erp_core/__init__.py` are package markers/docstrings only; their presence is not implemented functionality. Root `AGENTS.md` defines the cross-tool maintenance protocol for this Imprint memory.

## 4. Implemented Modules

### 4.1 Configuration — `imprint/src/imprint/config/`

- `settings.py` defines frozen dataclasses for signal, filtering, epoching, artifact rejection, P300, bootstrap, blink correction, countermeasure, attention evaluation, additional deception checks, session, synthetic generation, reproducibility, and `ImprintConfig`.
- Validation covers scalar types/ranges, channel counts and names, Nyquist/filter relationships, epoch/baseline relationships, session trial/block divisibility, configuration cross-field relationships, and generator ranges.
- `loader.py` reads TOML, rejects unknown/missing root sections and unknown keys, applies recursive mapping overrides, explicitly builds typed settings, and exposes `default_config_path()` / `load_config()`.
- `config/__init__.py` exports those settings, loader functions, and `GeneratorConfig(**overrides)`, a compatibility helper backed by central TOML.
- `default.toml` sections: `signal`, `filtering`, `epoching`, `artifact_rejection`, `p300`, `bootstrap`, `blink_correction`, `countermeasure`, `session`, `synthetic`, `reproducibility`, `evaluation`, `reporting`.
- Some values describe future algorithms only. A configured bootstrap, correction, countermeasure, or reporting option does not mean its algorithm/output exists.

### 4.2 Core — `imprint/src/imprint/core/`

- `events.py`: `EventLabel` has `PROBE`, `IRRELEVANCE`, `TARGET`. Frozen `StimulusEvent` stores participant/trial/block IDs, label, onset seconds, and sample index; validates non-empty IDs, enum label, finite nonnegative onset, and nonnegative integer sample.
- `recording.py`: `ChannelRole` (`BRAIN`, `EYE`, `OTHER`), frozen `ChannelInfo`, and frozen `Recording`. Recording data is a real finite NumPy array shaped `(channels, samples)`, with positive sampling rate; channel count must match rows and names be unique. Events must be `StimulusEvent` instances and within sample bounds. Metadata is a shallow read-only mapping and rejects evaluation-only keys (including nested mappings/lists). The array is marked read-only without copying; callers must not mutate via another alias. Properties: `n_channels`, `n_samples`, `duration_s`, `channel_names`, `signal_unit` (`"V"`).
- `interfaces.py`: abstract `DataSource.load()` calls `_load()` and checks the return is a `Recording`.

### 4.3 Synthetic data — `imprint/src/imprint/data/synthetic/`

- `components.py`: `time_axis`, independent seeded RNG streams, `brain_noise`, `alpha_rhythm`, `line_noise`, and `slow_drift`; component amplitudes are configured in µV and returned in volts. These are approximate components, not validated physiological or spatial models.
- `generator.py`: `generate_base_recording` returns zeros; `generate_components` returns named components; `generate_recording` sums them and checks shapes. Accepts `SyntheticSettings` or `ImprintConfig`; no participant condition or event is embedded. `GeneratorConfig` compatibility is exported from the package.
- `source.py`: `SyntheticDataSource(config=None, *, events=(), participant_id=None, recording_id=None)` uses central config, adds brain/eye channel metadata and source/seed provenance, and returns a `Recording`. If exact eye names are unset, it uses generic `EYE_HORIZONTAL` / `EYE_VERTICAL` placeholders when there are exactly two eye channels. It does not generate events, participant truth, or CIT waveforms; optional events must be supplied.
- `participant.py`: `ParticipantCondition` (`KNOWS`, `DOES_NOT_KNOW`); frozen `Participant` and `ParticipantCohort`; exact-count seeded assignment; schema-versioned JSON `save`, `load`, `to_dict`, `from_dict`. This is evaluation truth and must remain separate from analysis inputs.
- `events.py` re-exports the shared event model and label. `schedule.py` implements `generate_event_schedule()`: seeded shuffling of labels, evenly spaced intervals for legacy settings or random configured session intervals, sample-index conversion, unique trial IDs, and block assignment. Passing `ImprintConfig` with omitted counts derives 480 trials from current settings (80 Probe, 320 Irrelevance, 80 Target; 120 trials per block); this is a schedule, not a complete stimulus/EEG session.

### 4.4 Processing and analysis

- `processing/filtering.py`: `EEGFilter` applies validated zero-phase Butterworth filtering to all or selected channels and returns a new continuous Recording. It does not epoch or baseline-correct.
- `analysis/bootstrap.py`, `data_preparation.py`, and `recognition.py` contain analysis routines, but are not yet a stable integrated participant pipeline; they currently load configuration at module import time.
- `analysis/p300.py`: `measure_p300(epochs, config)` computes one configured-channel mean amplitude in volts per epoch over the configured half-open window. It consumes a structural processed-epoch protocol because no concrete epoch batch model/producer exists. Results preserve available event metadata and explicitly account for invalid measurements. The canonical `StimulusEvent` has no `stimulus_id`, so none is fabricated.
- `data/erp_core`, `evaluation`, `reporting`, and `cli` remain placeholders.

## 5. Function and API Inventory

The table prioritizes exported APIs and significant internal boundaries. Types below are source-declared where present; otherwise behavior is stated without inventing annotations.

| Name | Location | Parameters / return | Responsibility; dependencies; callers/status |
|---|---|---|---|
| `load_config(path=None, *, overrides=None)` | `config/loader.py` | `str\|Path\|None`, mapping overrides → `ImprintConfig` | Loads default or supplied TOML, applies overrides, builds and validates; uses `_build_config`, settings classes. Public, implemented. |
| `default_config_path()` | `config/loader.py` | none → `Path` | Resolves project `configs/default.toml` with installed-prefix fallback. Used by loader. |
| `GeneratorConfig(**overrides)` | `config/__init__.py` | keyword setting overrides → `SyntheticSettings` | Compatibility constructor through `load_config` + dataclass `replace`; validates. Public, implemented. |
| `ImprintConfig.to_dict()`, `.to_json(indent=2)`, `.save_effective_config(path)` | `config/settings.py` | JSON conversion / path → dict, string, `Path` | Exports effective settings and derived channel/trial counts; optionally includes supplied overrides per reproducibility setting. |
| `DataSource.load()` / abstract `_load()` | `core/interfaces.py` | no explicit arguments → `Recording` | Common adapter boundary and runtime return-type check; source subclasses implement `_load`. |
| `Recording(data, sampling_rate_hz, channels, events=(), metadata={})` | `core/recording.py` | NumPy array, rate, tuples, mapping → validated immutable wrapper | Validates signal, channel and event consistency, metadata policy; exposes five properties listed above. Used by `SyntheticDataSource`. |
| `measure_p300(epochs, config)` | `analysis/p300.py` | Structural processed-epoch batch and validated `ImprintConfig` → `P300MeasurementSet` | Measures configured brain-channel arithmetic mean over the configured half-open window; preserves event identity and records exclusions. |
| `StimulusEvent(participant_id, trial_id, block_id, label, onset_time_s, sample_index)` | `core/events.py` | identity, `EventLabel`, time, index → frozen event | Event record; condition is intentionally absent. Used by schedule and Recording. |
| `generate_base_recording(cfg)` | `data/synthetic/generator.py` | settings/config → `ndarray` zeros `(channels,samples)` | Allocates float64 signal in volts. |
| `generate_components(cfg)` | `data/synthetic/generator.py` | settings/config → `dict[str, ndarray]` | Builds 4 independently seeded background components. |
| `generate_recording(cfg=None)` | `data/synthetic/generator.py` | optional settings/config → `ndarray` | Sums components after shape checks; default config loaded centrally. |
| `component_rngs(cfg)` | `data/synthetic/components.py` | `SyntheticSettings` → RNG dict | Uses `SeedSequence.spawn(4)` so toggling one component leaves other streams stable. |
| `brain_noise`, `alpha_rhythm`, `line_noise`, `slow_drift` | `data/synthetic/components.py` | config + `np.random.Generator` → float64 array | Generate approximate independent component arrays; implementation details in §4.3. |
| `SyntheticDataSource.__init__(config=None, *, events=(), participant_id=None, recording_id=None)` | `data/synthetic/source.py` | config and optional metadata/events | Validates inputs, defaults to `load_config`; `load()` inherited; `_channel_metadata()` and `_load()` construct `Recording`. |
| `ParticipantCohort.save(path)`, `.load(path)`, `.to_dict()`, `.from_dict(data)` | `data/synthetic/participant.py` | path/object → persisted/versioned cohort | Persists evaluation-only condition truth as JSON schema `imprint.synthetic-participant-conditions.v1`. |
| `assign_participant_conditions(participant_ids, condition_counts, *, seed)` | `data/synthetic/participant.py` | sequence, mapping, seed → `ParticipantCohort` | Enforces unique IDs and exact counts; seeded permutation preserves ID order while shuffling allocation. |
| `generate_event_schedule(cfg, participant, n_probe=None, n_irrelevance=None, n_target=None, first_event_onset_s=None, inter_event_interval_s=None, trials_per_block=None, seed=None)` | `data/synthetic/schedule.py` | config, participant, optional counts/timing → `list[StimulusEvent]` | Generates reproducible shuffled labels and event times/sample indices/blocks; validates bounds and collisions. |

Important class attributes: `ChannelInfo(name, role, unit=None)`; `Participant(participant_id, condition)`; `ParticipantCohort(participants, seed)`. Settings dataclass fields are defined in `config/settings.py` and their defaults come from TOML, not constructors with local defaults.

## 6. Data Flow and Component Interactions

1. `load_config()` reads `configs/default.toml` unless a path is supplied; nested overrides are merged before typed construction and validation.
2. `SyntheticDataSource` receives that config (or loads the default), calls `generate_recording()`, creates channel metadata, and passes the signal, rate, optional supplied events, and descriptive provenance into `Recording`.
3. The generator gets independent random streams from one seed, creates four components, and sums them into a volts array. It creates no trial labels or evaluation condition.
4. `assign_participant_conditions()` creates a separate `ParticipantCohort`. `generate_event_schedule()` consumes a `Participant` but writes only participant/trial/block identifiers and stimulus label/timing to each event. A caller may provide these events to the source.
5. `EEGFilter` transforms continuous `Recording` values while preserving the recording contract. No epoching producer transforms recordings into a processed epoch batch. Task 17 accepts the structural epoch input described in §4.4; analysis has no truth join or report output.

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
| Evaluation truth is stored separately from events and recording metadata. | `ParticipantCohort` serialization and forbidden metadata key validation. | No condition field in StimulusEvent; eventual evaluation boundary still needs end-to-end enforcement. |
| Zero-copy Recording array is marked read-only. | Current implementation/docs. | Caller must not mutate backing array through aliases after handoff. |
| Synthetic model currently means background components only. | `generator.py` and `SyntheticDataSource` implementation. | No claim of CIT response or realistic full EEG; algorithm and physiology remain future decisions. |
| Generic eye names are semantic placeholders. | Source comments and TOML/README. | Hardware channel names remain unresolved; don't treat placeholders as acquisition inputs. |

## 9. Completed Tasks

This document setup establishes a verified baseline rather than claiming the 38-task audit is current proof for every historical task. The prior `IMPRINT_38_TASK_PROGRESS_AUDIT.md` dated 2026-11-26 records 8 done, 4 partial, 25 not done, and 1 not verified against its stated audit scope. Revalidate that task tally before relying on it as current status.

Inspected current implementation confirms: central typed TOML settings; Recording/event/source contracts; four synthetic background components; synthetic source; separate participant cohort truth; seeded event scheduling. See §§4–5 for exact paths and APIs.

## 10. Current Development Status

| Component / task | Status | Evidence-based implementation summary |
|---|---|---|
| Typed config and TOML loader | Implemented | Immutable dataclasses, strict parsing/keys, overrides, validation, effective-config serialization. |
| Recording, event, data source contracts | Implemented | Validated models and adapter boundary exist. |
| Synthetic background components | Implemented, limited model | Noise, alpha, line interference, drift in volts with seeded streams; no CIT response or spatial physiology. |
| Synthetic participant assignment | Implemented | Separate versioned truth record and exact seeded assignment. |
| Synthetic stimulus event schedule | Implemented | Seeded label ordering, timing, sample conversion, block IDs. |
| ERP Core and hardware sources | Not started | Package marker only; no adapter. |
| Blink/EOG synthesis | Not started | No blink or eye artifact generation. |
| Continuous source-independent filtering | Implemented, limited | `processing/filtering.py`; preserves continuous Recording contract. |
| Epoch extraction, baseline correction, artifact handling | Not implemented | No processed-epoch producer/model exists. |
| Task 17 P300 measurement | Implemented | `analysis/p300.py`; configured channel/window, mean in volts, event metadata, explicit exclusions. |
| Bootstrap and participant recognition | Partial/unverified integration | Analysis routines exist but are not integrated and independently read config at import time. |
| Study evaluation and countermeasure assessment | Not implemented | No authoritative evaluation pipeline. |
| Reporting, CLI, end-to-end workflow | Not started | Package markers only. |

## 11. Known Limitations and Outstanding Issues

- Imprint cannot yet perform its intended scientific CIT analysis end to end: no epoching/baseline/artifact producer or concrete processed-epoch type connects continuous recordings to Task 17.
- Synthetic signals model background components only; they do not include event-related P300/CIT responses, blink artifacts, spatial covariance, channel coupling, or participant variability.
- Scheduled events are not automatically generated/attached by `SyntheticDataSource`; they must be passed in.
- No full truth-isolation boundary exists because participant analysis/evaluation modules are absent.
- Eye-channel labels are generic placeholders; physical channel/device names are undecided.
- Some configured analysis values are prospective; resampling policy, Fisher-test significance level, and other unresolved choices are explicitly left unspecified in TOML.
- `Recording` makes its array read-only but cannot prevent mutation through an external writable alias; callers must follow its ownership contract.
- The current top-level README's Imprint config filename statement is stale (`default.yaml` vs actual `default.toml`).
- The prior task audit describes a historical test rerun; this documentation task did not execute tests. See §13.

## 12. Next Development Tasks

These are known missing responsibilities, not an invented priority order:

| Objective | Relevant modules / reuse | Dependencies and constraints |
|---|---|---|
| Add blink and eye-artifact model | `data/synthetic/components.py`, `SyntheticSettings`, `StimulusEvent` | Requires decisions on timing/amplitudes and eye-channel behavior; maintain volts and deterministic seeds. |
| Add CIT response waveforms and separate generated truth workflow | `generator.py`, `ParticipantCohort`, event schedule, `Recording` | Keep truth outside Recording/events and participant-analysis inputs; define reproducibility/provenance. |
| Implement epoch extraction, baseline, artifact handling, and concrete processed-epoch model | `processing/`, `EpochSettings`, `ArtifactRejectionSettings`, `Recording`, `analysis.p300.ProcessedEpochs` | Task 17 structural consumer exists; producer must preserve alignment, timing, units, and rejection accounting. |
| Integrate participant analysis around Task 17 | `analysis/p300.py`, bootstrap, recognition | Remove analysis-time independent config reads and verify policies before claiming end-to-end results. |
| Implement study evaluation and truth boundary | `evaluation/`, `ParticipantCohort` | Analysis code must not receive condition truth; define evaluation inputs/results. |
| Implement ERP Core adapter | `data/erp_core/`, `DataSource`, `Recording` | Requires actual data format/licensing/source details and mappings. |
| Implement reports and orchestration | `reporting/`, `cli/`, reproducibility/report settings | Must serialize effective config/provenance and connect completed stages. |

## 13. Testing and Verification

- Test framework: pytest. Imprint tests also include `test_filtering.py` and Task 17 `test_p300.py`.
- Packaging config in `imprint/pyproject.toml`: pytest `testpaths = ["tests"]`, `pythonpath = ["src"]`.
- Documented commands from `imprint/`: `python -m pip install -e ".[test]"` and `python -m pytest`.
- Existing tests cover config parsing/validation, Recording contracts, source behavior, filtering (requires SciPy), synthetic signal properties/reproducibility, participant truth, event scheduling, and Task 17 P300 behavior.
- Task 17 focused tests: `python -m pytest tests/test_p300.py -q` — 22 passed. Suite excluding filtering: `python -m pytest --ignore=tests/test_filtering.py` — 165 passed. Full `python -m pytest` was attempted but collection stopped because SciPy is absent from the configured environment (`ModuleNotFoundError` in `test_filtering.py`).
- Physical hardware, acquisition timing, and external ERP Core integration are untested/not available in this package.

## 14. Development Environment

- Imprint requires Python `>=3.11`; it uses standard-library `tomllib`.
- `imprint/pyproject.toml` runtime dependency: `numpy>=1.24`; optional `test` extra: `pytest>=8.0`; build backend: setuptools (`setuptools>=68`).
- Root `Pipfile` separately pins the legacy repository environment. It is not Imprint's package dependency declaration.
- Install and run Imprint tests from its directory using commands in §13. The package uses a `src/` layout.
- `SyntheticDataSource()` and generator compatibility helpers load `configs/default.toml`; pass `load_config(...)` to inject overrides.
- No Imprint CLI or runnable end-to-end application entry point exists.

## 15. Change History

| Date | Change | Components | Verification |
|---|---|---|---|
| 2026-12-01 | Established root AI protocol and Imprint-only implementation memory after inspecting current Imprint files; documented pre-existing uncommitted state without changing implementation. | `AGENTS.md`, `PROJECT_PROGRESS.md` | Documentation/source inspection only; no tests run. |
| 2026-12-02 | Implemented Task 17 deterministic P300 measurement using centralized configuration and a structural processed-epoch protocol; added immutable measurement/exclusion results and scientific boundary tests. Fixed default-config parsing for two existing TOML sections and removed import-time config loading; aligned the unresolved bootstrap method with its config test. Updated status for filtering and analysis code already present in source. | `analysis/p300.py`, `config/settings.py`, `config/loader.py`, `config/__init__.py`, `configs/default.toml`, `tests/test_p300.py`, `tests/test_config.py`, `PROJECT_PROGRESS.md` | Focused and broader test results reported in task completion response. Full suite blocked at collection by missing SciPy in the configured environment. |

