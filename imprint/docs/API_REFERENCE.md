# API reference

What every module in this repository does, which APIs it exposes and what each one does. Written from the source code on 2026-12-21; loader entries updated 2026-12-22. If this document and the code disagree, the code is right.

The repository holds two separate codebases that share no code:

| Part | Location | Purpose |
|---|---|---|
| **Imprint** | `imprint/src/imprint/` | P300 Concealed Information Test (CIT): decides, per participant, whether they recognise a "Probe" item |
| **Research code** | `src/` | Target / NonTarget P300 classification on the public BNCI2014-008 dataset (MNE, xDAWN, LDA) |

Names starting with `_` are internal helpers. They are listed briefly after the public APIs of their module.

## Contents

- [Imprint: how the pieces fit](#imprint-how-the-pieces-fit)
- [config](#config) · [core](#core) · [processing](#processing) · [analysis](#analysis) · [data.synthetic](#datasynthetic) · [data.erp_core](#dataerp_core) · [evaluation](#evaluation) · [reporting](#reporting) · [demo](#demo)
- [Research code (`src/`)](#research-code-src)
- [Behaviour worth knowing](#behaviour-worth-knowing)

---

## Imprint: how the pieces fit

`ParticipantAnalysisPipeline.analyze()` runs this chain:

```
Recording (volts, channels × samples)
  → EEGFilter              band-pass 0.1–30 Hz
  → EEGEpoching            −0.2 s to 1.5 s around each event
  → ArtifactRejection      drop epochs over 150 µV peak-to-peak
  → BaselineCorrection     subtract the −0.2 to 0 s mean
  → measure_p300           mean Pz amplitude, 300–600 ms
  → data_preparation       group by Probe / Target / Irrelevance
  → calculate_recognition_decision
  → ParticipantAnalysisResult → report (JSON)
```

The values above are the defaults in `imprint/configs/default.toml`.

**Switched off (commented out):** both reaction-time checks. See [reenabling-checks.md](guides/reenabling-checks.md).

---

## config

Loads `configs/default.toml` into frozen, validated dataclasses. Invalid values raise an error when the object is created.

### `config/loader.py`

| API | What it does |
|---|---|
| `default_config_path() -> Path` | Returns the path of `imprint/configs/default.toml`. It does not check that the file exists; `load_config` does. |
| `load_config(path=None, *, overrides=None) -> ImprintConfig` | Reads the TOML file, deep-merges `overrides` (nested dictionaries by section) over it, validates everything and returns the config. A relative path that does not exist is resolved against the `configs/` folder. Overrides are recorded in the result as JSON. Raises `FileNotFoundError` for a missing file and `ValueError` for bad TOML, unknown or missing sections and keys, or invalid values. |

Internal: `_is_dict`, `_reject_unknown_keys`, `_required` check TOML shapes; `_as_tuple` turns a TOML list into a tuple and keeps a missing optional setting as `None`; `_merge` applies overrides; `_build_config` builds the settings objects.

### `config/__init__.py`

| API | What it does |
|---|---|
| `GeneratorConfig(**overrides) -> SyntheticSettings` | Older constructor kept for compatibility. Loads the default config, returns its `synthetic` section with `overrides` applied, and validates it. |

The package also re-exports `load_config`, `default_config_path` and every settings class.

### `config/settings.py`

| Class | TOML section | What it holds and checks |
|---|---|---|
| `SignalSettings` | `[signal]` | Sampling rate, channel counts and names, primary P300 channel, optional eye channel names. The brain count must match the names, the unit must be `"V"`, brain and eye names must not overlap. |
| `FilteringSettings` | `[filtering]` | Butterworth cutoffs, zero-phase flag, optional order. `validate(sampling_rate)` checks `0 < low < high < Nyquist`. |
| `EpochSettings` | `[epoching]` | Epoch and baseline bounds in seconds. The baseline must lie inside the epoch. |
| `ArtifactRejectionSettings` | `[artifact_rejection]` | Peak-to-peak threshold (µV), brain-channels-only flag, whether a fully rejected recording is inconclusive. |
| `P300Settings` | `[p300]` | Channel and window (ms). Only `mean_amplitude` is supported. |
| `BootstrapSettings` | `[bootstrap]` | Iterations, recognition threshold, minimum Probe epochs, `with_replacement` (default) or `without_replacement`. |
| `BlinkCheckSettings` | `[blink_check]` | Eye channel or pair, blink threshold, time to look after each picture, window, minimum pictures, share difference and significance level. The window must fit within the time after the picture, which must not be longer than the shortest interval between pictures. |
| `CountermeasureSettings` | `[countermeasure]` | Irrelevance comparison threshold and the reaction-time difference rule (50 ms, minimum trials). |
| `AttentionEvaluationSettings` | `[attention_evaluation]` | Attention threshold (0–1). |
| `AdditionalDeceptionChecksSettings` | `[additional_deception_checks]` | Irrelevance-vs-Irrelevance threshold and reaction-time anomaly settings. |
| `SessionSettings` | `[session]` | Experiment design: pictures, repetitions, blocks, timing. |
| `SyntheticSettings` | `[synthetic]` | Noise amplitudes and bands for synthetic EEG. Channel count, rate and seed come from other sections. |
| `SyntheticP300Settings` | `[synthetic_p300]` | Simulated P300 latency, width, amplitudes and channel gains. |
| `SyntheticEyeSettings` | `[synthetic_eye]` | Simulated blinks and sideways eye movements: rate, size, length, timing, the share that reaches each brain channel, how often deliberate blinkers blink on Probe, and the calibration recording. |
| `EogRegressionSettings` | `[eog_regression]` | The frequencies of the calibration from which the eye signal amounts are learned. |
| `ReproducibilitySettings` | `[reproducibility]` | Default seed and provenance capture flags. |
| `ImprintConfig` | whole file | All of the above plus reporting settings. Also checks consistency between sections. |

Properties and methods:

| API | What it does |
|---|---|
| `SessionSettings.picture_count` / `.total_trials` / `.trials_per_block` | Derived counts (by default 12 pictures, 480 trials, 120 per block). |
| `SyntheticSettings.n_samples` / `.duration_realized_s` | Sample count for `duration_s`, and the duration that count really covers. |
| `SyntheticSettings.validate()` | Checks all generator settings, including Nyquist limits. |
| `ImprintConfig.to_dict()` | Effective configuration as a dictionary, including derived counts and recorded overrides. |
| `ImprintConfig.to_json(indent=2)` | The same as sorted JSON. |
| `ImprintConfig.save_effective_config(path) -> Path` | Writes that JSON to a file, creating folders. |

---

## core

The data contracts everything else shares.

### `core/events.py`

| API | What it does |
|---|---|
| `EventLabel` | `PROBE`, `IRRELEVANCE`, `TARGET`. |
| `StimulusEvent(participant_id, trial_id, block_id, label, onset_time_s, sample_index, stimulus_id=None)` | One stimulus. `stimulus_id` defaults to `trial_id`. Rejects empty IDs, negative times and IDs that contain a participant condition. |
| `ReactionTimeEventKind` | `STIMULUS`, `RESPONSE`, `OTHER`. |
| `ReactionTimeEvent(participant_id, event_id, event_kind, onset_s, duration_s, sample_index, trial_type, ...)` | One source event with its original timing. Missing optional fields are `None`; problems found by an adapter are listed in `issues`. Created by `data.erp_core` and read by `analysis/reaction_time.py`. |

### `core/randomness.py`

Random numbers for both the simulated signal and the analysis. Only the condition assignment in `evaluation/ground_truth.py` makes its own. The old import path `imprint.data.synthetic.randomness` still points here; use `imprint.core.randomness` in new code.

| API | What it does |
|---|---|
| `validate_seed(seed) -> int` | Requires a non-negative integer. |
| `participant_rng(root_seed, participant_id, stream) -> Generator` | Reproducible generator for a named analysis step and participant. The analysis pipeline uses it. |
| `participant_key(participant_id)` | Stable hash of the ID. |
| `RNGPlan(root_seed, participant_id=None)` | Named streams for synthetic data: `generator(stream)` creates one; `provenance()` describes all of them. |

### `core/recording.py`

| API | What it does |
|---|---|
| `ChannelRole` | `BRAIN`, `EYE`, `OTHER`. |
| `ChannelInfo(name, role, unit=None)` | One channel. `unit`, when given, must be `"V"`. |
| `Recording(data, sampling_rate_hz, channels, events=(), metadata={})` | Continuous EEG shaped `(channels, samples)` in volts. Checks finite data, matching channel count, unique names, and that each event's sample index matches its onset time. Marks the array read-only **without copying it** and freezes the metadata. Refuses metadata keys such as `condition` or `ground_truth`. |
| `.n_channels`, `.n_samples`, `.duration_s`, `.channel_names`, `.signal_unit` | Read-only properties. |

Internal: `_freeze_metadata` checks and recursively freezes metadata.

### `core/value_validation.py`

Shared checks. The number checks return the value when it is valid and raise `ValueError` naming the setting when it is not; `config/settings.py` uses them.

| API | What it does |
|---|---|
| `validate_observable_text(value, *, field)` | Raises if the text contains a condition word (`knowing`, `innocent`, `inattentive`, …), ignoring case and punctuation. This stops ground truth leaking through IDs or metadata. It cannot recognise codes or aliases that contain no condition word. |
| `finite_real(name, value)` | Accepts a finite `int` or `float`. Rejects booleans, NaN, infinity and NumPy numbers. |
| `fraction(name, value)` | The same, and between 0 and 1 inclusive. |
| `positive_int(name, value) -> int` | Accepts an `int` above 0. Rejects booleans and NumPy integers. |

### `core/interfaces.py`

| API | What it does |
|---|---|
| `DataSource` | Base class for data providers. Subclasses implement `_load()`. |
| `DataSource.load() -> Recording` | Calls `_load()` and checks that it returned a `Recording`. |

---

## processing

Signal operations. Each returns new objects and leaves its input unchanged.

### `processing/filtering.py`

| API | What it does |
|---|---|
| `EEGFilter(config: FilteringSettings, channel_names=None)` | Band-pass filter. `channel_names` limits it to some channels; by default all are filtered, including eye channels. |
| `.transform(recording) -> Recording` | Zero-phase Butterworth (order 4 unless configured) applied forward and backward. Raises if `zero_phase` is false, a channel is unknown or the recording is too short. |

### `processing/epoching.py`

| API | What it does |
|---|---|
| `EpochBatch(data, sampling_rate_hz, events, channels=(), times=None, signal_unit="V", recording_id=None)` | Read-only copy of epochs shaped `(epochs, channels, samples)` with one event per epoch. |
| `.n_epochs`, `.n_channels`, `.n_samples`, `.labels`, `.participant_ids`, `.trial_ids`, `.block_ids` | Sizes and per-epoch identities. |
| `EEGEpoching(config: EpochSettings)` / `.transform(recording) -> EpochBatch` | Cuts one window per event (end excluded). Raises if any window falls outside the recording; nothing is clipped. |

### `processing/artifact_rejection.py`

| API | What it does |
|---|---|
| `ArtifactRejection(config: ImprintConfig)` / `.transform(epochs) -> ArtifactRejectionResult` | Drops an epoch if any screened channel's peak-to-peak value is above the threshold. Screens brain channels only unless configured otherwise. |
| `RejectedEpoch` | Index, event, worst peak-to-peak (µV) and the offending channels. |
| `ArtifactRejectionResult` | Accepted epochs, rejected records, total, threshold and policy. |
| `.accepted_count`, `.rejected_count`, `.rejected_fraction` | Counts. |
| `.poor_recording` | True only when **every** epoch was rejected. |
| `.inconclusive_required` | `poor_recording` and the policy says that makes the result inconclusive. |

### `processing/baseline.py`

| API | What it does |
|---|---|
| `BaselineCorrection(config: EpochSettings)` / `.transform(epochs) -> EpochBatch` | For each epoch and channel, subtracts the mean of the baseline interval from the whole epoch. |

### `processing/eog_regression.py`

| API | What it does |
|---|---|
| `remove_eye_signal(recording, calibration, settings: EogRegressionSettings) -> Recording` | Fits slopes from the eye channels to the brain channels on the slow part of the calibration (0.5 to 6 Hz) and subtracts the predicted eye signal. Raises `ValueError` if the calibration is not a separate recording of the same participant, session and setup, or if the fit is not possible. |

Internal: `_slow_part`, `_fit_slopes`, `_check_calibration`, `_identity`, `_rows`. See [EOG_AND_BLINK_LOGIC.md](EOG_AND_BLINK_LOGIC.md).

---

## analysis

### `analysis/pipeline.py`: `ParticipantAnalysisPipeline(config)`

| Method | What it does |
|---|---|
| `analyze(recording, *, participant_id, recording_quality, calibration_recording=None) -> ParticipantAnalysisResult` | **The main entry point.** Checks blinks on the original recording, removes the eye signal if a calibration recording is given, then runs the rest of the chain. Returns `INCONCLUSIVE` without running a bootstrap if every epoch was rejected, a group is empty or there are fewer than two Irrelevance items. |
| `preprocess(recording) -> ArtifactRejectionResult` | Filter, epoch, reject. |
| `measure(recording) -> P300MeasurementSet` | `preprocess`, then baseline correction and P300 measurement. |
| `prepare_amplitudes(measurements)` | Calls `data_preparation`. |
| `run_recognition(probe, irrelevant, irrelevant_dict, target, recording_quality, *, blink_check, participant_id) -> RecognitionResult` | Calls `calculate_recognition_decision` with a participant-specific random stream. |
| `run_primary_bootstrap(probe, irrelevant, *, participant_id) -> BootstrapResult \| None` | Probe-vs-Irrelevance bootstrap alone; `None` if data is insufficient. Not called by `analyze`. |
| `run_attention_check(target, irrelevant, *, participant_id) -> CheckResult` | Attention check alone. Not called by `analyze`. |

Internal: `_measure_accepted_epochs` (baseline + measurement), `_validate_participant` (all events and metadata belong to `participant_id`).

### `analysis/p300.py`

| API | What it does |
|---|---|
| `measure_p300(epochs, config) -> P300MeasurementSet` | Takes an `EpochBatch`, or any object with the same fields. Mean amplitude of the P300 channel over `[start, end)` of the window, in volts, one per epoch. Epochs with non-finite values are recorded as exclusions. Raises `P300InputError` for a malformed batch, a missing or non-brain channel, or a window outside the epoch. |
| `P300Measurement` | Amplitude plus participant, trial, stimulus, block, label, sample and window. |
| `P300Exclusion` | Same identity fields plus the reason. |
| `P300MeasurementSet` | `measurements` and `exclusions`. |
| `P300InputError` | Input contract violation. |

Internal: `_validate_epochs`.

### `analysis/data_preparation.py`

| API | What it does |
|---|---|
| `data_preparation(measurement_set)` | Returns `(probe, target, irrelevant, irrelevant_by_stimulus_id)`: three amplitude lists and a dictionary for the Irrelevance items. |

### `analysis/bootstrap.py`

| API | What it does |
|---|---|
| `bootstrap(first, second, first_group_name, second_group_name, *, config, rng, seed) -> BootstrapResult` | For each iteration draws the same number of values (the smaller group's size) from both groups and records both means and whether the first is higher. `seed` is only recorded. |
| `evaluate_bootstrap(result) -> float` | Fraction of rounds where the first group's mean was higher. |

Internal: `_validate_amplitudes`.

### `analysis/recognition.py`

| API | What it does |
|---|---|
| `calculate_recognition_decision(probe_amplitudes, irrelevant_amplitudes, irrelevant_dict, target_amplitude, recording_quality, *, blink_check, config, rng, seed) -> RecognitionResult` | Applies the blink check first: detected gives `INCONCLUSIVE`, not checked gives `None`, and the other checks are not run. Otherwise runs the four checks below. If Probe count, attention or quality fails: `INCONCLUSIVE`. Otherwise bootstraps Probe against Irrelevance: `RECOGNISE` if the rate is at least 0.90, else `NOT_RECOGNISE`. An Irrelevance detection sets `investigation_required` but does not change the decision. |
| `evaluate_probe_count(probe_count, *, config) -> CheckResult` | At least 10 Probe epochs. |
| `evaluate_recording_quality(quality_passed) -> CheckResult` | Wraps the caller's quality flag. |
| `evaluate_attention(target_amplitudes, irrelevance_amplitudes, *, config, rng, seed) -> CheckResult` | Bootstraps Target against Irrelevance; passes if the rate is at least 0.8. |
| `insufficient(threshold, reason) -> CheckResult` | Builds the `INSUFFICIENT_DATA` result. Also used by `blink_check.py`. |
| `evaluate_irrelevant_vs_irrelevant(irrelevance_dict, *, config, rng, seed) -> CheckResult` | Compares each Irrelevance item with all the others pooled. The first item reaching 0.99 gives `DETECTED`. Fewer than two items or bad data gives `INSUFFICIENT_DATA`. |

Internal: `_validate_dependencies`.

### `analysis/results.py`

| Type | What it holds |
|---|---|
| `RecognitionDecision` | `RECOGNISE`, `NOT_RECOGNISE`, `INCONCLUSIVE`. |
| `CheckStatus` | `PASSED`, `DETECTED`, `INSUFFICIENT_DATA`, `CONFIGURATION_UNRESOLVED`. |
| `CheckResult` | `passed`, `measured_value`, `threshold`, `reason`, optional `status`. |
| `BootstrapRoundResult` / `BootstrapResult` | One round / all rounds with seed, sample size and method. |
| `RecognitionResult` | Decision, checks, rate, threshold, rounds, investigation flag, optional reaction-time results. |
| `ParticipantAnalysisResult` | Participant ID, measurements, recognition, rejection, quality, and whether the eye signal was removed. Refuses data belonging to another participant. Properties: `valid_measurement_count`, `excluded_measurement_count`, `rejected_epoch_count`. |

### `analysis/blink_check.py`

| API | What it does |
|---|---|
| `check_blinks(recording, config) -> CheckResult` | Compares the share of Probe and Irrelevance pictures with a blink. `DETECTED`, `PASSED` or `INSUFFICIENT_DATA`; the reason gives the counts and p-value. Raises `ValueError` if the first configured channel is not an eye channel. |

Internal: `_eye_signal`, `_has_blink`, `_samples`. See [EOG_AND_BLINK_LOGIC.md](EOG_AND_BLINK_LOGIC.md).

### `analysis/reaction_time.py` (switched off)

The whole file is commented out, so nothing below can be imported. See [reenabling-checks.md](guides/reenabling-checks.md).

| API | What it does |
|---|---|
| `extract_event_linked_reaction_times(events, *, sampling_frequency_hz=None) -> ReactionTimeExtraction` | Pairs each stimulus with exactly one following response. Ambiguous, missing or out-of-order cases are kept with a status and no time. Uses timestamps, or sample indices when a sampling rate is given. |
| `evaluate_reaction_time_anomalies(extraction, *, config) -> ReactionTimeAnomalyResult` | Modified z-score on log reaction times within one participant; flags values beyond 3.5. |
| `evaluate_initial_reaction_time_difference(extraction, *, config, participant_id=None, require_participant_identity=False) -> InitialReactionTimeDifferenceResult` | Compares median Probe and Irrelevance times using correct responses only; detects a difference above 50 ms. |
| `ReactionTimeAnomalyResult.anomaly_proportion` | Flagged share of scored trials. |

Types: enums `ReactionTimeLinkStatus`, `ReactionTimeTimingBasis`, `ReactionTimeIssueKind`; records `EventLinkedReactionTime`, `ReactionTimeIssue`, `ReactionTimeExtraction`, `ScoredReactionTimeCandidate`, `ReactionTimeDifferenceExclusion`, and the two result classes above. The input types `ReactionTimeEvent` and `ReactionTimeEventKind` are in `core/events.py`.

---

## data.synthetic

Generates reproducible fake EEG for testing. Amplitudes are provisional model settings, not physiology.

### `source.py`

| API | What it does |
|---|---|
| `SyntheticDataSource(config=None, *, events=(), participant_id=None, recording_id=None, seed=None, p300_profile=None, extra_probe_blink_chance=0.0)` | A `DataSource` producing one synthetic `Recording`. A `p300_profile` without `events` raises `ValueError`. `extra_probe_blink_chance` is the chance of an extra blink after each Probe picture; it is not saved in the metadata. |
| `.load() -> Recording` | Six brain and two eye channels of background noise. With events, also ordinary blinks and sideways eye movements. With a profile, also P300 responses. Metadata records the seed, random streams and effective config. Without `eye_channels` configured, the eye channels are named `EYE_HORIZONTAL` and `EYE_VERTICAL`. |

Internal: `_channel_metadata`, `_load`.

### `generator.py`

| API | What it does |
|---|---|
| `generate_recording_data(cfg=None, *, seed=None, participant_id=None, events=(), channels=None, p300_profile=None, duration_s=None, extra_probe_blink_chance=0.0) -> ndarray` | Sums all background components, the optional P300 component and, with events, the eye signals. |
| `generate_components(cfg, *, seed=None, participant_id=None, n_samples=None) -> dict` | Returns `brain_noise`, `alpha`, `line_noise` and `drift` separately. |
| `generate_base_recording(cfg, *, n_samples=None) -> ndarray` | An all-zero array of the right shape. |

Internal: `_synthetic_settings` accepts either config type.

### `components.py`

| API | What it does |
|---|---|
| `time_axis(cfg, n_samples=None)` | Sample times in seconds. |
| `component_rngs(cfg, *, seed=None, participant_id=None)` | One independent generator per component. |
| `brain_noise(cfg, rng, n_samples=None)` | 1/f (pink) noise scaled to the configured standard deviation. |
| `alpha_rhythm(cfg, rng, n_samples=None)` | 8–12 Hz oscillation with a slowly varying envelope. |
| `line_noise(cfg, rng, n_samples=None)` | 50 Hz mains sine per channel. |
| `slow_drift(cfg, rng, n_samples=None)` | Sum of very low-frequency sines scaled to the configured peak. |

Internal: `_sample_count`.

### `eye_signals.py`

| API | What it does |
|---|---|
| `generate_eye_signals(*, n_samples, sampling_rate_hz, channels, events, settings, rng, extra_probe_blink_chance=0.0) -> ndarray` | Returns blinks and sideways eye movements as `(channels, samples)` in volts. Movements go to the first eye channel, blinks to the second, and each brain channel gets its configured share of both. Ordinary blinks follow pictures of any type; extra blinks follow Probe pictures only. Blinks that overlap do not add up. Raises `ValueError` unless there are exactly two eye channels. |
| `make_calibration(session, config) -> Recording` | Returns the 1-minute calibration recording of a simulated session: blinks in the first half, looking right and left in the second. It has the same participant, session and seed, its own background signal, and no events. The session needs a `participant_id`. |

Internal: `_ordinary_blinks`, `_probe_blinks`, `_add_blink`, `_eye_movements`, `_spread_to_channels`.

### `p300_generation.py`

| API | What it does |
|---|---|
| `P300ResponseProfile(probe_amplitude_uv, irrelevance_amplitude_uv, target_amplitude_uv, selected_irrelevance_count=0, selected_irrelevance_amplitude_uv=None)` | Amplitudes per stimulus type, as plain Python numbers; negative or NumPy `float32` values raise `ValueError`. A `selected_irrelevance_count` above 0 needs `selected_irrelevance_amplitude_uv`. Carries no condition label. `to_dict()` serialises it. |
| `generate_p300_component(*, n_samples, sampling_rate_hz, channels, events, primary_channel, settings, profile, rng) -> ndarray` | Adds a Gaussian pulse after each event to every brain channel, scaled by channel gain. `selected_irrelevance_count` Irrelevance pictures can be chosen at random; every trial of a chosen picture gets the higher amplitude. Asking for more pictures than the schedule has raises `ValueError`. |
| `response_support_duration_s(settings) -> float` | How long after onset a response can last: four pulse widths after the peak, plus latency variation, which is limited to three standard deviations. |

### `schedule.py`

| API | What it does |
|---|---|
| `generate_event_schedule(cfg, participant_id, n_probe=None, n_irrelevance=None, n_target=None, first_event_onset_s=None, inter_event_interval_s=None, trials_per_block=None, seed=None) -> list[StimulusEvent]` | Shuffled trial list. With an `ImprintConfig` and no counts it uses the session design and random 2–3 s intervals; otherwise all three counts are required and intervals are fixed. Intervals run from one onset to the next. Repeats of the same picture share a `stimulus_id`. |
| `required_recording_duration_s(events, config, *, include_p300=False) -> float` | Recording length needed after the last event: the longest of the picture duration, the analysis epoch and, if included, the P300 response. |

---

## data.erp_core

Development adapters for the ERP CORE P3 dataset. ERP CORE is not a CIT experiment, so only its Target stimuli map to an Imprint label.

### `source.py`

| API | What it does |
|---|---|
| `ERPCoreSource(dataset_root, participant_id, *, event_mapping=None, event_selection=ERPCoreEventSelection.TARGET_ONLY, raw_reader=read_raw_eeglab)` | A `DataSource` for one participant such as `sub-001`. `participant_id` property returns it. |
| `.load() -> Recording` | Reads the sidecar, channel, event and `.set` files, checks they agree with each other and with expected values (1024 Hz, 30 EEG + 3 EOG channels, microvolts), and returns a `Recording` in volts. No filtering or resampling. |
| `.load_source_stimuli() -> tuple[ERPCoreStimulusEvent, ...]` | All 200 stimuli with ERP CORE's own labels (`ERPCoreStimulusLabel`), kept separate from Imprint labels. |
| `read_raw_eeglab(set_path) -> RawEEG` | Loads an EEGLAB file with `read_raw_with_mne`, or `read_raw_with_scipy` when MNE is not installed. |
| `discover_participants(dataset_root)` | Sorted IDs from `participants.tsv`. |
| `decode_stimulus_code(code) -> StimulusCode \| None` | Turns a two-digit code into block target and shown letter; `StimulusCode.is_target` compares them. |
| `EventMapping` / `TargetOnlyMapping` | Protocol for mapping stimuli to labels (`label_for(stimulus)` returns a label or `None`) / the default, which maps targets only. `AllStimuliMapping` gives every stimulus its ERP CORE label. |
| `RawEEG` | Reader output: data, rate, channel names, annotations. |
| `ERPCoreSourceError`, `MissingAssetError`, `DatasetMismatchError`, `UnsupportedEventCodeError` | Errors. |

Internal: `_read_json`, `_read_tsv`, and the `_file`, `_validate_*`, `_parse_events`, `_check_against_set` methods.

### `reaction_time.py`

| API | What it does |
|---|---|
| `parse_erp_core_p3_events(events_tsv, *, participant_id, event_metadata_json=None) -> tuple[ReactionTimeEvent, ...]` | Turns an events file into reaction-time events, taking response correctness from `task-P3_events.json`. Bad values are noted on the event instead of raising. |

Internal: `_resolve_event_metadata_path`, `_load_event_levels`, `_parse_nonnegative_float`, `_parse_sample`.

### `inspector.py`

A command-line dataset report: `python inspector.py --root <ERP_CORE folder> --out-dir <folder>`.

| API | What it does |
|---|---|
| `inspect_dataset(root, task="P3", set_reader=mne_set_reader) -> dict` | Builds a manifest of the whole dataset. |
| `inspect_subject(root, sub, task, roles, expected_trials, set_reader) -> dict` | Checks one participant's files and records issues and warnings. |
| `render_report(manifest) -> str` | Manifest to Markdown. |
| `main(argv=None) -> int` | Writes `dataset_manifest.json` and `erp_core_dataset_inspection.md`. |
| `mne_set_reader(set_path) -> dict` | Reads a `.set` header. |
| `documented_roles(events_json)` / `documented_trial_count(events_json)` | Event-code roles / trial count from the documentation text. |
| `read_json(path)` / `read_tsv(path)` | File readers. |

---

## evaluation

The only place that knows the true condition of a simulated participant. The analysis code never imports it.

### `ground_truth.py`

| API | What it does |
|---|---|
| `ParticipantCondition` | `KNOWING`/`KNOWS`, `INNOCENT`/`DOES_NOT_KNOW`, `COUNTERMEASURES`, `INATTENTIVE`, `DELIBERATE_PROBE_BLINKERS`. |
| `Participant(participant_id, condition)` | One participant's truth. |
| `ParticipantCohort(participants, seed)` | The set of participants. |
| `.condition_for(participant_id)` | Looks up a condition. |
| `.to_dict()`, `.save(path)`, `ParticipantCohort.from_dict(data)`, `ParticipantCohort.load(path)` | JSON round trip, using the schema `imprint.synthetic-participant-conditions.v1`. |
| `assign_participant_conditions(participant_ids, condition_counts, *, seed) -> ParticipantCohort` | Assigns exact numbers of each condition in a reproducible shuffle. |
| `ground_truth_for_recording(recording, cohort)` | Condition of the participant named in the recording's metadata. |

### `synthetic_generation.py`

| API | What it does |
|---|---|
| `response_profile_for_condition(condition, settings) -> P300ResponseProfile` | Turns a condition into amplitudes. Innocent: Probe equals Irrelevance. Countermeasures: every trial of the selected Irrelevance pictures raised (one picture by default). Inattentive: everything scaled down. Knowing and blinkers: larger Probe. |
| `extra_probe_blink_chance(condition, settings) -> float` | `deliberate_blink_chance` for `DELIBERATE_PROBE_BLINKERS`, otherwise 0. |
| `generate_recordings_for_cohort(config, cohort, events_by_participant=None, *, seed=None) -> dict[str, Recording]` | One recording per participant, carrying no condition labels, creating schedules if none are given. |

### `generate_edf_records.py`

| API | What it does |
|---|---|
| `generate_synthetic_edf_records(ParticipanIDs, condition_counts, config, outputputPath) -> None` | Creates simulated people and saves a session and a calibration for each as EDF+ in `outputputPath`. The true answers go to `answers/true_answers.json` next to that folder, replacing an older answers file. Creates nothing if a code is not allowed or a person already has files. |

Run as a command, it creates the five demo people in `imprint/storage/`. From `imprint/src`: `pipenv run python -m imprint.evaluation.generate_edf_records`.

### `study.py`

| API | What it does |
|---|---|
| `evaluate_study(results, cohort) -> dict` | Outcome counts and rates overall and per condition, plus confusion matrix, accuracy, sensitivity, specificity, precision, F1 and 95% Wilson intervals. Binary metrics use only conclusive Knowing and Innocent participants. Participants without a result count as `missing`. |

Internal: `_safe_ratio`, `_wilson_interval`, `_empty_counts`, `_summarize_counts`.

---

## reporting

### `reporting/participant.py`

| API | What it does |
|---|---|
| `generate_participant_report(result) -> dict` | JSON-ready dictionary: decision and checks, every P300 measurement and exclusion, artifact rejection, and whether the eye signal was removed. Leaves out raw EEG and participant conditions. The report's `schema_version` is 1. |
| `save_participant_report(result, output_path) -> Path` | Writes that report to a JSON file, creating folders. |

Internal: `_to_json_value`. `imprint/cli/` contains no commands yet.

---

## demo

The examiner demo. The web page is in `demo/frontend/` and has its own [README](../src/imprint/demo/frontend/README.md).

### `demo/server.py`

| API | What it does |
|---|---|
| `create_app(sessions_folder, page_folder) -> FastAPI` | Creates the program that serves the built page and answers its requests from the EDF+ files in `sessions_folder`. Without a built page it still answers the requests. |

| Request | Reply |
|---|---|
| `GET /api/people` | Every prepared person, as an ID and a code such as "Participant 3" |
| `GET /api/sessions/{id}` | Channels, length and all pictures of one session, as JSON |
| `GET /api/signals/{id}` | The signals in µV as 32-bit little-endian floats, one channel after the other. They pass through `EEGFilter` for the screen only |

Errors are `{"error": "..."}`: 404 for an unknown person, 500 for a missing or unreadable file. The program never reads the true answers. [Issue 48](https://github.com/ZiadElsisi/eeg-p300-recognition-assessment/issues/48) describes every field.

Run as a command from `imprint/src`, it starts on http://127.0.0.1:8000: `pipenv run python -m imprint.demo.server`.

---

# Research code (`src/`)

Order of use: load → preprocess → split → classify → evaluate.

### `src/Utility/config.py`

Shared constants (seed 42, label codes, block and trial counts, folds, threshold, result folders).

| API | What it does |
|---|---|
| `find_project_root(marker="Pipfile.lock")` | Walks up to the folder holding the marker file, and prints it. |
| `sha256_file(path)` | File fingerprint. |

### `src/loaders/bnci2014_008.py`

| API | What it does |
|---|---|
| `load_bnci2014_008(subjects=None)` | Returns `(dataset, data)` through MOABB, downloading into `data/moabb` if needed. |

### `src/preprocessing/`

`Preprocessing_Setting.py` holds constants only: channels, event codes, 0.1–30 Hz, epoch −0.2 to 0.8 s.

| API | What it does |
|---|---|
| `pipeline.preprocess_eeg(raw, event_channel=…, event_id=None, artifact_threshold_uv=None, apply_notch=False, output_path=None, report_path=None, report_metadata=None) -> mne.Epochs` | Selects channels, finds events, filters, epochs with MNE's default pre-stimulus baseline, optionally rejects by absolute amplitude, verifies, and saves epochs and a JSON report. |
| `python -m src.preprocessing.pipeline` | Preprocesses all eight subjects. |
| `threshold_rejection.ArtifactRejection(method="autoreject", cv=5, random_state=42, n_jobs=-1)` | `fit(epochs)` learns thresholds from training data; `transform(epochs)` returns `(clean_epochs, log)`; `fit_transform` does both. `method` is `autoreject` or `global`. |

Internal: `_verify_units`, `_reject_by_absolute_amplitude`, `_count_artifact_rejections`, `_verify_baseline`.

### `src/Reporting/preprocessing_report.py`

| API | What it does |
|---|---|
| `save_report(report_path, epochs, counts, event_id, …, logger=None)` | Writes the preprocessing report as JSON with settings, counts and file hashes. Requires `report_metadata["raw_dataset_file"]`. |

### `src/validation/epoch_splitting.py`

| API | What it does |
|---|---|
| `get_block_ids(mat_path, epochs)` | Block number of each epoch, from trial start positions in the `.mat` file (35 trials, 5 per block). |
| `EpochManager()` | Manages train/test splits that never divide a block. |
| `.make_holdout_evaluation_splits()` | Splits every subject 80/20 by block and saves to `data/split_epochs/`. |
| `.load_epochs(subject_id, split="train")` | Loads a saved split. |
| `.make_cv_splits(epochs, labels, mat_path, n_splits=5, seed=42)` | Stratified block-wise folds as `(train_idx, test_idx)` pairs. |

### `src/features/feature_extraction.py`

| API | What it does |
|---|---|
| `automatic_feature_window_construction(epochs, offset=3, threshold=0.8)` | Starts a new time window wherever the scalp pattern of Target minus NonTarget changes (cosine similarity at or below the threshold). |
| `SpatialFilter(n_components=8)` | xDAWN wrapper: `fit`, `transform`, `fit_transform`, `set_n_components`. |
| `FeatureExtraction(cropping_start=0, cropping_end=800, n_channels=8, n_components=8, threshold=0.8, offset=3)` | `fit` learns the spatial filter and windows; `transform` returns a table of window means in µV; `fit_transform` does both. |
| `target_extraction(epochs)` | Table of event labels. |

### `src/models/LDA_pipeline.py`

| API | What it does |
|---|---|
| `EEGClassifier(estimator=None, feature_extractor=None, artifact_rejection=None, artifact_method="autoreject")` | Artifact rejection → features → scaling → LDA. |
| `.fit(epochs)` / `.predict_proba(epochs)` / `.predict(epochs, threshold=0.5)` | Train / Target probability / class codes. Prediction also rejects artifacts, so it can return fewer rows than given. |
| `.get_last_transformed_epochs()` | The epochs that survived, for matching true labels. |
| `EvaluationReporter.evaluate(y_true, y_pred, y_prob)` | Returns metrics, precision-recall data, confusion matrix and ROC data. |
| `.hold_out_evaluation(subjects, epoch_manager)` | Trains on pooled training blocks, tests on held-out blocks, saves CSV and plots. |
| `.cross_validation(subjects, epoch_manager)` | 5-fold block-wise evaluation, saves per-fold metrics. |
| `run_holdout_evaluation(subjects)` | Runs both of the above. |

### `src/evaluation/subject_dependent_5fold.py`

| API | What it does |
|---|---|
| `SubjectDependent5FoldCV().run()` | 5-fold evaluation per subject; saves metrics, splits, confusion matrices and a manifest in `results/subject_dependent/`. See the first item under [Behaviour worth knowing](#behaviour-worth-knowing). |
| `.save_subject_folds_results(subject_id, epochs_path, raw_path)` | Writes one subject's files. |
| `assert_no_group_overlap(groups, train_idx, test_idx)` | Raises if a block is on both sides. |
| `sha256_file(path)` | File fingerprint. |

### `src/evaluation/loso.py`

Leave-one-subject-out: train on seven subjects, test on the eighth.

| API | What it does |
|---|---|
| `LeaveOneOut().run(verbose=False)` | Runs every fold and saves results. |
| `.load_all_subjects()` | All epochs plus a subject number per epoch. |
| `.make_loso_folds(subject_ids)` | One fold per subject. |
| `.assert_fold_integrity(fold, subject_ids)` | Raises `LeakageError` if the test subject leaks into training. |
| `.evaluate_fold(fold, epochs)` | Trains and scores one fold. |
| `.summarize(fold_df)` / `.save_loso_results()` | Mean and standard deviation / CSV output. |

### `src/analysis/pz_primary_analysis.py`

| API | What it does |
|---|---|
| `main()` | ERP comparison at Pz (primary) and Fz (exploratory), 300–500 ms; writes tables, a figure and notes. |
| `mean_uv(evoked, channel)` | Mean amplitude in that window, in µV. |

### `src/simulation/`

| API | What it does |
|---|---|
| `synthetic_p300.generate_synthetic_p300(n_target=60, n_nontarget=240, …, seed=42, trigger_shift_ms=0.0, include_p300=True)` | Returns `(X, y, times)`: white-noise epochs with a Gaussian added to targets. |
| `synthetic_p300.get_channel_weights(channels)` | P300 strength per channel. |
| `timing_validation.estimate_p300_latency_ms(times, target_average, nontarget_average)` | Fits a Gaussian to the difference wave and returns its peak time. |
| `run_synthetic_scenarios.py` | A script (no functions): runs six scenarios, checks detected latency shifts, saves plots and a summary. |

`main.py` at the repository root is empty.

---

# Behaviour worth knowing

Found while reading the code for this document. Nothing was changed.

1. **The saved per-subject 5-fold results are cumulative.** `SubjectDependent5FoldCV.run()` never clears `fold_results`, `split_records` or `total_cm` between subjects. `subject_1_fold_metrics.csv` has 5 rows, subject 2 has 10 and subject 8 has 40. From subject 2 onward each summary and confusion matrix includes earlier subjects, so `all_subjects_summary.csv` and `overall_summary.csv` are affected too.
2. **Preprocessing rejects no artifacts by default.** `preprocess_eeg` has `artifact_threshold_uv=None`, its `__main__` run does not pass one, and the constant `ARTIFACT_THRESHOLD_UV = 70.0` is unused there.
3. **The preprocessing report nests too much.** `verification`, `counts` and `saved_epochs` sit inside `configuration`, and `saved_epochs.sha256` is the hash of the raw file, not of the saved epochs.
4. **A recording is "poor" only when every epoch is rejected.** Losing most epochs does not by itself make a result inconclusive.
