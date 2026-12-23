# Imprint — System Architecture Specification

**Task:** IMPRINT-02 — Define Implementation Architecture  
**Status:** Architecture baseline for implementation  
**Scope:** The software foundation and analysis workflow covered by the first 38 implementation tasks.  
**Project structure:** Existing repository structure is retained; this document does not create a second project.

---

## 1. Purpose and scope

This document defines the responsibilities, boundaries, data contracts, dependencies, and execution flow for Imprint. It is the implementation reference for Tasks 03–38.

The architecture must support:

- Synthetic EEG generation for controlled software and decision-logic testing.
- Loading and adapting the selected ERP Core data.
- A common recording representation.
- Filtering, event-based epoching, baseline correction, artifact handling, and EOG regression where the source supports it.
- P300 measurement and Probe-versus-Irrelevance bootstrap analysis.
- Target-based attention checks and inconclusive safeguards.
- Participant-level analysis and study-level evaluation.
- Reproducible runs and traceable reports.

### Scope boundary

This architecture covers the pre-hardware software and analysis work. It does **not** claim to implement or validate physical Cyton acquisition, stimulus presentation, photodiode timing, hardware trigger wiring, real-time streaming, a web dashboard, FastAPI services, or database deployment. Those belong to later system/hardware work.

The Imprint CIT workflow uses **Probe, Irrelevance, and Target** event categories. Target is an attention check; the primary recognition comparison is Probe versus Irrelevance. Do not silently replace this with a conventional Target-versus-NonTarget oddball classifier.

The ERP Core dataset is not an actual CIT dataset. Any pseudo-Probe transformation used for evaluation must be explicitly labelled as an evaluation transformation, not as genuine incident-ground-truth data or proof of real-world CIT performance.

---

## 2. Architectural principles

1. **One responsibility per component.** A module should have a clear reason to change.
2. **Source independence.** Processing and analysis consume standardized contracts, not source-specific objects or loaders.
3. **Explicit data flow.** Inputs and outputs are passed explicitly; avoid hidden global state.
4. **Ground-truth isolation.** Recognition code must not receive synthetic condition labels or evaluation labels.
5. **Reproducibility.** Randomness, effective configuration, source identity, and software revision must be traceable.
6. **Fail visibly.** Invalid recordings, missing channels, unsupported events, and insufficient data must produce explicit errors or defined inconclusive outcomes—not silent fallback behavior.
7. **Scientific semantics are explicit.** Event meanings, units, time bases, channel names, and decision thresholds must be documented.
8. **Test at boundaries.** Each component has unit tests; source adapters have contract tests; end-to-end paths have integration tests.
9. **No premature platform coupling.** The pre-hardware analysis package should not depend on a future web UI, database, or physical acquisition device.

---

## 3. Existing repository structure and ownership

The current structure is retained:

```text
imprint/
├── pyproject.toml
├── README.md
├── .gitignore
├── configs/
│   └── default.yaml
├── src/
│   └── imprint/
│       ├── __init__.py
│       ├── config/
│       │   ├── __init__.py
│       │   └── settings.py
│       ├── core/
│       │   ├── __init__.py
│       │   ├── recording.py
│       │   └── interfaces.py
│       ├── data/
│       │   ├── __init__.py
│       │   ├── synthetic/
│       │   └── erp_core/
│       ├── processing/
│       ├── analysis/
│       ├── evaluation/
│       ├── reporting/
│       └── cli/
└── tests/
```

### `config/`

Owns typed configuration loading, defaults, validation, and configuration serialization. It does not perform signal processing or make scientific decisions.

### `core/`

Owns stable, source-independent domain contracts: recording and event models, shared enums, interfaces/protocols, and result data-transfer objects where appropriate. It must remain independent of source adapters and scientific implementations.

### `data/synthetic/`

Owns synthetic signal generation, participant-condition simulation, event generation, and reproducible random-number handling. It produces an analysis-facing recording plus a separate evaluation-only ground-truth object.

### `data/erp_core/`

Owns dataset discovery/loading, dataset-specific channel and event mapping, unit handling, and conversion into the shared recording contract. It may implement the documented pseudo-Probe evaluation transformation, but that transformation must be explicit and traceable.

### `processing/`

Owns source-independent signal transformations: filtering, epoch extraction, baseline correction, artifact detection/rejection, EOG regression when supported, and processing-quality summaries. It does not decide recognition.

### `analysis/`

Owns participant-level scientific measurements and decisions: P300 measurement, equal-count bootstrap, Target attention check, blink/countermeasure checks, recognition outcome, and inconclusive reasons. It must not load datasets or access ground truth.

### `evaluation/`

Owns study-level comparison of completed participant results with authorized evaluation labels, aggregation, and metrics. It is the only layer permitted to join predictions with ground truth.

### `reporting/`

Owns rendering/export of already-computed results and provenance. It must not recalculate recognition decisions or alter results.

### `cli/`

Owns command-line entry points and application orchestration. It selects configured components and passes dependencies to them; it does not contain scientific algorithms.

### `tests/`

Owns unit, contract, integration, leakage, and regression tests. Tests should use small deterministic fixtures where possible.

---

## 4. Layered architecture

```text
                 CLI / Application Orchestration
                              |
                    Validated Configuration
                              |
                    Source Selection / Factory
                              |
             +----------------+----------------+
             |                                 |
       Synthetic Source                  ERP Core Adapter
             |                                 |
             +----------------+----------------+
                              |
                   Core Recording Contract
                              |
                       Processing
       filter -> epoch -> baseline -> artifact handling
                              |
                   Processed Epochs Contract
                              |
                         Analysis
      P300 -> bootstrap -> attention/checks -> decision
                              |
                  Participant Analysis Result
                              |
                         Evaluation <------ Evaluation-only Ground Truth
                              |
                    Study Metrics / Results
                              |
                         Reporting
```

The diagram shows conceptual flow. Configuration is passed to components that need it. Ground truth is not on the analysis path.

---

## 5. Core data contracts

The following contracts are architectural requirements. Exact class names and signatures are finalized during implementation, but their semantics must not drift.

### 5.1 Recording

Represents one continuous participant recording.

Required conceptual fields:

| Field | Contract |
|---|---|
| `data` | Numeric continuous EEG array |
| `sampling_rate_hz` | Positive sampling frequency |
| `channel_names` | Ordered names corresponding exactly to the first data dimension |
| `events` | Structured event records in the same recording time base |
| `participant_id` | Pseudonymous participant/session identifier |
| `metadata` | Analysis-safe source and acquisition metadata; no hidden ground truth |

**Array convention:** `data.shape == (n_channels, n_samples)`.

The unit of EEG data must be explicit and consistent. Prefer a canonical internal unit (volts) if all adapters can convert correctly; otherwise include a mandatory unit field and validate it. Never assume volts or microvolts based only on array magnitude.

The Recording model validates:
- two-dimensional data;
- channel count equals `len(channel_names)`;
- finite positive sampling rate;
- unique/valid channel names;
- event sample indices within recording bounds;
- supported event labels;
- explicit signal unit.

The model should not embed an MNE `Raw` object as its only public contract. An adapter may use MNE internally, but the shared contract should remain understandable and testable.

### 5.2 Event

Each event represents one stimulus onset.

Required conceptual fields:

| Field | Contract |
|---|---|
| `sample_index` | Integer onset sample in the continuous recording |
| `event_label` | Controlled category: `PROBE`, `IRRELEVANCE`, or `TARGET` |
| `trial_id` | Unique trial identifier |
| `stimulus_id` | Identifier for the presented picture/stimulus |
| `block_id` | Block identifier where available |

Optional fields may include source event code, timestamp, stimulus category, and event metadata. Optional metadata must not carry hidden condition labels into analysis.

The event vocabulary is domain-level and source-independent. Source adapters map dataset-specific event codes to this vocabulary only when the mapping is scientifically justified. Unknown or ambiguous codes must be reported, not guessed.

### 5.3 Processed epochs

Processing returns a distinct processed-data object rather than mutating the source Recording in place.

It must preserve:
- epoch array and documented dimension order;
- sampling rate and channel names;
- event/trial identity for every epoch;
- event category for every epoch;
- epoch time vector or enough information to reconstruct it exactly;
- baseline interval and processing parameters;
- retained/rejected status and rejection reasons;
- processing quality summary.

Recommended epoch convention: `(n_epochs, n_channels, n_times)`. This differs intentionally from continuous Recording convention and must be documented.

### 5.4 Participant analysis result

Represents the result for one participant, independent of their true condition.

It should contain:
- participant identifier;
- outcome enum: `RECOGNIZES`, `DOES_NOT_RECOGNIZE`, or `INCONCLUSIVE`;
- Probe and Irrelevance measurement summaries;
- bootstrap summary and configured iteration count;
- Target attention-check result;
- blink/countermeasure check results where applicable;
- deception flags, if raised by defined checks;
- explicit inconclusive reason codes;
- analysis/configuration provenance reference.

Do not collapse `INCONCLUSIVE` into either positive or negative recognition.

### 5.5 Ground truth and evaluation labels

Ground truth is a separate evaluation-only contract, not a field on Recording or ParticipantAnalysisResult.

For synthetic data it may include simulated condition and generator parameters. For real dataset transformations it must identify the source dataset, transformation method, and limitations.

Only evaluation code may join this object with completed analysis results. The analysis API must not accept it.

---

## 6. Source abstraction

The system requires a common source contract. The interface should express the minimum operations required by the application, not source-specific implementation details.

Conceptual contract:

```python
class EEGSource(Protocol):
    def load_recording(self, participant_id: str) -> Recording:
        ...
```

A source may additionally expose participant/session discovery through a separate optional capability if the application needs it. Do not force every source to implement unrelated methods.

Implementations:

- `SyntheticSource`: creates a deterministic Recording for a requested participant/seed/configuration and provides evaluation labels through a separate evaluation-only channel.
- `ERPCoreSource`: loads a real participant/session, maps supported channels and events, handles documented units, and returns a Recording.

The source factory or application composition layer chooses the implementation. Processing must not instantiate or import concrete source classes.

Source adapters must not:
- run recognition decisions;
- select thresholds based on evaluation labels;
- silently fabricate missing channels;
- silently relabel ambiguous events;
- expose ground truth through Recording metadata.

---

## 7. Processing architecture

Processing accepts a Recording and validated processing configuration. It returns processed epochs plus quality/provenance information.

Conceptual sequence:

1. Validate input recording and required channels.
2. Apply configured filtering.
3. Extract epochs from event sample indices.
4. Apply baseline correction.
5. Perform configured artifact handling.
6. Apply EOG regression only when valid EOG channels/data and a defined fitting strategy are available.
7. Produce retained epochs, rejection records, and quality summary.

Important constraints:

- Filtering and epoching must use the correct sampling rate and time base.
- Event and trial identifiers must survive every transformation.
- The processing implementation must not use participant ground truth.
- Fit-based transformations must be fitted only on data permitted by the evaluation design. For cross-validation workflows, any learned preprocessing must be fitted within training folds and applied to held-out data appropriately.
- A dataset-specific preprocessing configuration may be necessary, but deviations from the project-intended baseline must be explicit and recorded.
- Do not assume every public dataset provides EOG channels. If EOG regression cannot be supported, report that capability as unavailable rather than pretending correction occurred.

---

## 8. Analysis architecture

Analysis accepts processed epochs and analysis configuration. It does not accept a source, raw dataset path, or ground-truth labels.

The participant analysis sequence is conceptually:

1. Validate required event categories and minimum usable data.
2. Measure the configured P300 feature (including the project-defined Pz/time-window measurement).
3. Compare Probe and Irrelevance using equal-count bootstrap sampling.
4. Evaluate Target as a separate attention/validity check.
5. Apply configured blink and countermeasure checks when the required signals are available.
6. Apply the defined decision policy.
7. Return a ParticipantAnalysisResult with outcome, evidence summaries, flags, and inconclusive reasons.

Scientific thresholds and exact rules must come from the approved project analysis specification/configuration. Architecture does not independently invent or tune them.

The analysis result must make clear whether a check was:
- passed;
- failed;
- unavailable/not applicable;
- inconclusive due to insufficient data.

A missing EOG channel, for example, must not be represented as a successful blink check.

---

## 9. Evaluation architecture

Evaluation accepts completed participant results and separately supplied evaluation labels.

It computes study-level metrics and preserves denominators.

Requirements:
- distinguish detection, false positives, false negatives where defined, and inconclusive outcomes;
- report the denominator used for every metric;
- state how inconclusive participants are treated;
- stratify results by relevant simulated condition when appropriate;
- never feed evaluation labels back into analysis;
- keep synthetic validation claims separate from real-dataset evaluation claims.

ERP Core pseudo-Probe transformations must be described as a proxy evaluation procedure. They do not establish genuine CIT ground truth.

---

## 10. Dependency rules

| Component | May depend on | Must not depend on |
|---|---|---|
| `core` | Python standard library and minimal foundational types | data adapters, processing algorithms, analysis, evaluation, reporting |
| `config` | configuration/validation libraries and core enums if needed | concrete source and scientific implementations |
| `data` | `core`, `config`, dataset libraries | analysis decisions, evaluation metrics, reporting |
| `processing` | `core`, `config`, numerical/EEG libraries | concrete source adapters, ground truth, evaluation |
| `analysis` | `core`, `config`, processed-data contract | concrete sources, ground truth, reporting |
| `evaluation` | `core` result/label contracts, `config` where needed | source generation, participant decision internals |
| `reporting` | result and evaluation contracts | concrete source adapters, recognition calculations |
| `cli` / application composition | public interfaces of modules | duplicated scientific algorithms |

Avoid circular imports, global mutable state, hidden file reads, and concrete-source imports from downstream processing/analysis.

The CLI/application composition layer is the appropriate place to instantiate concrete sources and connect implementations.

---

## 11. Configuration flow

The application loads and validates configuration once, then passes relevant typed sections to components.

```text
configs/default.yaml
        |
Configuration Loader
        |
Validated Configuration
  |       |        |        |
Source  Processing Analysis Evaluation
```

Components must not independently search for or read arbitrary YAML files. Every run must preserve the effective configuration (including overrides), not merely the path to the default file.

Configuration should separate:
- signal/source settings;
- preprocessing settings;
- analysis and decision settings;
- synthetic-generation settings;
- evaluation settings;
- reproducibility settings.

Dataset-specific deviations must be named and recorded rather than silently overwriting the project baseline.

---

## 12. Error handling and quality states

Use explicit domain errors for invalid recording structure, unsupported event mapping, missing required channels, invalid configuration, missing dataset assets, and processing failures.

Use defined result states for scientifically valid but insufficient data. For example, too few usable Probe epochs should produce an explicit inconclusive result according to the approved rule, not an unhandled crash or an invented negative result.

Logs should include run ID, pseudonymous participant ID, source, configuration reference, processing summary, and error context. Do not log ground-truth labels into analysis logs or expose unnecessary participant information.

---

## 13. Reproducibility and provenance

Every run should record:
- run identifier and timestamp;
- source type and dataset/version where applicable;
- pseudonymous participant/session identifier;
- effective configuration and overrides;
- random seed(s);
- code revision/version where available;
- processing and analysis parameter summaries;
- software/dependency versions where practical;
- output references and completion/error status.

Use explicit random-number-generator instances rather than global random state. Synthetic generation and bootstrap sampling must receive controlled seeds or generator objects.

Reproducibility claims should account for numerical-library and hardware-dependent nondeterminism.

---

## 14. Testing strategy

### Unit tests
- Recording shape, units, channel and event validation.
- Configuration validation and defaults.
- Epoch boundaries and baseline behavior.
- Artifact/rejection bookkeeping.
- P300 measurement calculations.
- Equal-count bootstrap sampling.
- Decision behavior for insufficient data and attention-check failure.

### Source contract tests
Run the same contract suite against each source:
- returns a valid Recording;
- channel count matches data;
- event indices are valid;
- event labels use the controlled vocabulary;
- units and sampling rate are explicit;
- source metadata is present without leaking ground truth.

### Integration tests
- synthetic source → Recording → processing;
- ERP Core adapter → Recording → processing;
- processed epochs → participant analysis;
- participant results + evaluation labels → study metrics;
- result → report serialization.

### Leakage tests
- analysis function signatures and inputs contain no ground-truth object;
- Recording metadata contains no synthetic condition label;
- changing evaluation labels cannot change an already-produced participant analysis result;
- evaluation is the only operation that joins predictions and ground truth.

### Regression and reproducibility tests
- fixed seed reproduces synthetic output;
- equal-count bootstrap remains equal-count;
- known no-P300 control does not spuriously behave like the positive synthetic case under the test's defined tolerance;
- insufficient data remains inconclusive;
- held-out participants do not enter training, feature selection, threshold tuning, or hyperparameter selection in LOSO workflows.

---

## 15. Future integration boundary

The proposal describes a broader platform involving BrainFlow acquisition, synchronized stimulus presentation, FastAPI, WebSockets, PostgreSQL, EDF+ storage, and a React/TypeScript dashboard. Those are future integration concerns, not dependencies of this pre-hardware analysis package.

When hardware integration begins, introduce an acquisition adapter that converts the acquisition stream and synchronized event markers into the same Recording/event contracts. Do not make the scientific processing pipeline depend directly on BrainFlow or the dashboard.

Physical validation remains necessary for trigger timing, channel mapping, sample loss, reference/bias configuration, signal quality, and actual P300 morphology. Software simulation and public datasets cannot prove those hardware properties.

---

## 16. Implementation sequence for subsequent tasks

The following sequence respects architectural dependencies:

1. Task 03: typed, validated configuration and effective-config capture.
2. Task 04: Recording and event domain models with validation.
3. Task 05: source interface and source contract tests.
4. Tasks 06–12: synthetic source and isolated ground truth.
5. Tasks 13–17: processing contracts and signal-processing operations.
6. Tasks 18–21: bootstrap, recognition, safeguards, and Target attention check.
7. Tasks 22–25: EOG/blink and additional countermeasure checks.
8. Tasks 26–28: participant orchestration, participant results, and study evaluation.
9. Tasks 29–32: ERP Core adapter, explicit evaluation transformation, and channel compatibility.
10. Tasks 33–38: integration, provenance, tests, CLI, documentation, and final validation.

This is a dependency-aware implementation sequence. It does not authorize skipping scientific validation or changing the agreed project scope.

---

## 17. Architecture acceptance criteria

- [ ] Existing repository structure is retained; no duplicate project is created.
- [ ] Every package has a documented responsibility.
- [ ] The architecture and data-flow diagrams are documented.
- [ ] Recording and Event contracts are specified, including units and array dimensions.
- [ ] Continuous data and epoched data have distinct, documented shapes.
- [ ] Synthetic and ERP Core sources implement one common source contract.
- [ ] Processing is independent of concrete source implementations.
- [ ] Analysis is independent of concrete sources and ground truth.
- [ ] Probe/Irrelevance/Target semantics are explicit; Target is not merged into the primary recognition comparison.
- [ ] Participant analysis and study evaluation are separate.
- [ ] Ground truth is evaluation-only.
- [ ] Configuration is loaded centrally and passed explicitly.
- [ ] Error, quality, and inconclusive states are defined.
- [ ] Reproducibility and provenance requirements are documented.
- [ ] Unit, contract, integration, leakage, and regression testing boundaries are defined.
- [ ] Hardware/platform dependencies are explicitly deferred to the appropriate later phase.

---

## 18. Final architecture rule

A change in EEG source must not require rewriting processing or recognition logic. A change in reporting must not change scientific results. Evaluation labels must never influence participant-level recognition. Every module must have explicit inputs, outputs, responsibilities, and dependencies.

This document is the architecture baseline for implementation of IMPRINT-03 through IMPRINT-38. Any later change to these boundaries should be documented as an architecture decision and reviewed for scientific and leakage implications.
