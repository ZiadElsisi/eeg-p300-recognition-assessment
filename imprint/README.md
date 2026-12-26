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
│   ├── demo/             The demo program, and its web page in demo/frontend/
│   └── reporting/        Result and provenance output
├── tests/
├── docs/                 Documentation; start at docs/README.md
├── AGENTS.md, CLAUDE.md  Rules for AI coding agents
└── pyproject.toml
```

These directories define ownership boundaries. Their presence does not mean that later scientific functionality is implemented.

## Install and test

Use Python 3.11 and Pipenv. Pipenv finds the `Pipfile` at the repository root, so everyone gets the same package versions. From this directory:

```sh
python -m pip install pipenv
pipenv sync --dev
pipenv run pytest -q
```

When Imprint needs a new package, add it to both the root `Pipfile` and `pyproject.toml`, then update `Pipfile.lock`.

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

`[synthetic].duration_s` (10 seconds by default) is used for standalone generation without a schedule. Full experiment generation calls `generate_recordings_for_cohort(config, cohort)`; it creates each participant's complete event schedule first, then `SyntheticDataSource` calculates duration from the latest actual onset. Every event has a `stimulus_id` distinct from its per-occurrence `trial_id`; scheduled IDs repeat for the configured presentations of the same item, allowing per-stimulus analysis. Direct event construction without an explicit stimulus ID falls back to its trial ID. The 2–3 second intervals are onset-to-onset, so picture duration is not added between trials. Recording length is the later of the configured initial lead-in and the final event onset plus its required margin: the longer of the picture duration and the analysis epoch end, extended to the P300 support when that is longer and P300 is enabled. The provisional Gaussian has explicit finite support through four width SDs after its peak; latency jitter is clipped to three configured SDs. Samples are allocated as `ceil(duration_s * sampling_rate)` and the realized duration is `n_samples / sampling_rate`. The approximate 20-minute session value does not constrain recording length.

Background EEG generation remains separate from the optional synthetic P300 component. To add event-locked P300 waveforms, pass a `P300ResponseProfile` to `SyntheticDataSource` with the event tuple. The evaluation-only `generate_recordings_for_cohort(config, cohort, events_by_participant=None)` helper can generate the session schedule itself or accept a supplied schedule, maps each cohort condition to a numeric profile, then calls the source; it returns ordinary `Recording` objects without condition fields or labels. The generator itself sees only that profile and the stimulus events. Each `P300Measurement` and `P300Exclusion` retains the event's `stimulus_id`; analysis data preparation uses it to group repeated Irrelevance amplitudes by picture identity. The Gaussian waveform, amplitudes, channel gains, timing support, and condition mapping are provisional simulation assumptions, not validated physiology. Probe/Irrelevance/Target event responses are supported. Filtering, epoching, artifact rejection, baseline correction, P300 measurement, and standalone recognition checks are implemented. The reusable participant pipeline and study/report APIs are implemented and focused-tested; the 800-person notebook now exercises the reusable pipeline. The separate 48-level background/noise/repetition grid shown in the study plan is not implemented.

The current provisional condition mapping is:

| Evaluation condition | Synthetic response profile |
|---|---|
| Knowing | Probe amplitude exceeds Irrelevance; Target also receives a response. |
| Innocent | Probe and Irrelevance amplitudes match; Target receives a response. |
| Countermeasures | Knowing profile plus a seeded selection of Irrelevance pictures (one by default); every trial of a selected picture is elevated to a Probe-like amplitude. This is a simplified scenario, not a behavioral model. |
| Inattentive | Probe, Irrelevance, and Target amplitudes are scaled down, weakening the attention-check response. |
| Deliberate Probe Blinkers | Same neural response profile as Knowing, plus extra blinks on about 60% of Probe pictures. The analysis does not know this label: more blinks on Probe than on Irrelevance pictures give an inconclusive result. |

The default provisional model uses a 400 ms peak latency, 100 ms Gaussian width, 8 µV recognized/Target responses, 2 µV baseline responses, 0.5 µV trial amplitude standard deviation, and 0 ms latency jitter. Pz receives the largest configured gain, other brain channels receive smaller per-name gains, and eye channels receive none. These values exist to control reproducible test simulations; they are not claims about validated physiology.

## Create the demo sessions

One command creates the five people for the demo, one of each condition, in a mixed order. Run it from `imprint/src`:

```sh
pipenv run python -m imprint.evaluation.generate_edf_records
```

It saves a session and a calibration for `P001` to `P005` in `imprint/storage/sessions/`, and the true answers in `imprint/storage/answers/true_answers.json`. If one of the five people already has a session or calibration file, it stops and changes nothing. To create them again, delete `imprint/storage/` first. Run it with `-m` as shown; starting the file directly fails, because it uses relative imports. Git ignores `imprint/storage/`; do not commit these files.

## Start the demo

[Create the demo sessions](#create-the-demo-sessions) first. Then build the web page once, and again whenever it changes. This needs Node.js and, for `npm ci`, the internet. Run it from this directory:

```sh
cd src/imprint/demo/frontend && npm ci && npm run build
```

Start the program from `imprint/src`, then open http://127.0.0.1:8000:

```sh
pipenv run python -m imprint.demo.server
```

Press Ctrl+C to stop it. The program works without the internet, accepts connections only from the same computer, and never sends a true answer. To work on the page itself, see its [README](src/imprint/demo/frontend/README.md).

## Configuration decisions

The TOML comments identify approved values, existing implementation defaults, inferred choices, and unresolved decisions. The approved experiment settings include six brain channels (`Fz`, `Cz`, `Pz`, `P3`, `P4`, `Oz`) plus two eye channels (eight acquisition channels total), 0.1–30 Hz filtering, −0.2 to 1.5 second epochs, a −0.2 to 0 second baseline, 150 µV peak-to-peak brain-channel rejection, Pz mean amplitude from 300–600 ms, Probe/Irrelevance comparison, a minimum of 10 Probe epochs, 1,000 bootstrap iterations, a 0.90 recognition threshold, and the 12-picture, 480-trial, four-block session design.

The existing synthetic generator values and the new `[synthetic_p300]` waveform/channel settings are labeled provisional; they are not presented as approved physiological parameters. `[p300]` configures analysis measurement, while `[synthetic_p300]` configures the generated event-related waveform. Bootstrap supports `without_replacement` and `with_replacement`, and preserves the equal-count rule: every round draws `min(len(first_group), len(second_group))` values from each group. The default is `with_replacement`; `equalize_samples` must remain true for this primary comparison. Recognition consumes derived P300 amplitudes and an upstream recording-quality result. Blink and reaction-time checks are not integrated into this recognition version. Learning signal quality remains future Task 30 work. Eye-channel/device names and Fisher-test policy remain unresolved. The two-set interpretation of the probe pictures and approximate duration are marked inferred. Task 25 RT choices require protocol-owner approval; the modified-z cutoff is not an approved IMPRINT threshold.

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

A shared Recording/source contract and synthetic generation code exist, including an opt-in provisional Gaussian P300 component and evaluation-only condition-to-profile orchestration. Filtering, epoching, artifact rejection, baseline correction, P300 measurement, bootstrap, and standalone recognition checks are implemented. Recognition requires derived measurements, validated config, RNG/seed, and quality state; RT checks are deferred from this version. A development-only ERP Core P3 event TSV adapter and source-neutral RT candidate extraction are present, but are not wired into recognition. Task 25 includes the Part 1 Irrelevance check, RT anomaly screen, and provisional Initial RT Difference implementation; the RT definitions and thresholds require protocol-owner approval. Task 26 pipeline, Task 27 participant report, Task 28 study evaluation, and Task 33 tests are implemented. The repaired `analysis/results.py` contract unblocks imports; focused Task 26–28 suites passed before the current recognition API change and have not yet been rerun. The CLI remains future work.

### EOG regression and blink checks (IMPRINT-22/23/24)

`processing/eog_regression.py` removes the eye signal from the brain channels when `analyze()` is given a calibration recording. For a simulated session, `make_calibration(session, config)` creates one. `analysis/blink_check.py` checks whether the participant blinks more on Probe pictures, and `analyze()` always runs it. The rules, settings and limits are in [EOG_AND_BLINK_LOGIC.md](docs/EOG_AND_BLINK_LOGIC.md).

### Recognition decision (IMPRINT-19)

`calculate_recognition_decision()` runs the pasted Task 19 probe-count, recording-quality, attention, per-item Irrelevance, and primary Probe-vs-Irrelevance bootstrap checks, after the blink check result that its caller passes in. It receives validated config, RNG, and seed from its caller to match the current bootstrap API. It has no RT check calls; those can be added separately later. The per-item Irrelevance check reports `PASSED`, `DETECTED`, or `INSUFFICIENT_DATA` (fewer than two items, or empty or non-finite measurements); only `DETECTED` sets `investigation_required`. The project still has no continuous-recording-to-decision orchestrator.

### Reaction-time event candidates (IMPRINT-25, Part 2)

**Switched off:** `analysis/reaction_time.py` is commented out, so the checks described below cannot be used now. See [reenabling-checks.md](docs/guides/reenabling-checks.md).

`analysis.reaction_time` provides a typed event-linked RT extraction contract separate from P300 recognition. It reports a candidate duration in milliseconds only when event order has exactly one stimulus awaiting response, exactly one subsequent response before the next stimulus, no unsupported event in between, and event row order agrees with available timestamps and sample indices. Timestamp differences are preferred when both event timestamps exist. If timestamps are absent, sample-index differences require an explicitly supplied positive sampling frequency; the synthetic default sampling rate is never assumed. Responses before the first stimulus, missing responses, multiple responses, invalid/non-chronological times, unknown response codes, metadata conflicts, and unmatched/ambiguous events remain explicit in link statuses or issues; invalid records never receive a candidate RT.

`data.erp_core.parse_erp_core_p3_events()` is a development/test adapter for the inspected ERP Core P3 TSV schema. It preserves participant and row identities, stimulus code/file, response code, onset/duration/sample, and reads response correctness from the dataset's `task-P3_events.json` definitions. It is not used by production IMPRINT processing and ERP Core behavior is not scientific validation of the IMPRINT protocol. The current tree also includes `data.erp_core.ERPCoreSource` and a P3 dataset inspector with committed manifest/report artifacts. The source adapter validates dataset sidecars, channels and event annotations, and defaults to mapping documented targets only; `load_source_stimuli()` exposes all stimuli with ERP Core labels. It has dedicated tests, but no repeatable load check because the raw dataset is not in the project. MNE is optional: without it, SciPy reads the files. The inspection report says headers were read for 40/40 participants, but contains one contradictory sentence about metadata-only participants and warns that MNE reports all channels as EEG; use `channels.tsv` for EOG roles.

`detect_reaction_time_anomalies(extraction, config=...)` applies the experimental within-participant log-RT modified-z screen. The configured `additional_deception_checks.reaction_time_anomaly_modified_z_cutoff` is 3.5, a conventional outlier-labeling cutoff, not a significance level or validated IMPRINT threshold. `reaction_time_anomaly_minimum_valid_trials` is a configurable computational floor (default 3), also provisional. `reaction_time_anomaly_response_policy` makes correctness handling explicit: the provisional default `include_all` includes correct, incorrect, and unknown-correctness responses; `correct_only` excludes incorrect and unknown-correctness links, which remain listed in the result. Neither policy is approved for IMPRINT. The result reports excluded links, policy-excluded links, issues, event identities, and scores. A zero log-RT MAD or fewer than the configured number of scored candidates returns `INSUFFICIENT_DATA`. When supplied to participant recognition, RT data must be accompanied by the participant ID associated with the P300 arrays and it must match the extraction. Since the existing amplitude arrays carry no ID, this is an explicit caller assertion; the function cannot verify that assertion against the upstream source. Missing or mismatched IDs yield `CONFIGURATION_UNRESOLVED`. RT results remain in `checks_dict`; insufficient/unresolved data do not set `investigation_required`, and a detection follows `countermeasure.deception_flag_on_detection`. The main P300 recognition statistic is unchanged.

`evaluate_initial_reaction_time_difference(extraction, config=..., participant_id=...)` implements a provisional engineering interpretation, not an approved scientific protocol: each stimulus is treated as a trial, only its unique valid response with known-correct status is eligible, and the first valid unambiguous pair is represented by the event-linked candidate. It compares Probe and Irrelevance separately within one participant, excludes Target, takes each category's median RT, retains signed `Probe − Irrelevance`, and detects only when the absolute difference is strictly greater than the configured 50 ms. Exactly 50 ms passes. The independent `countermeasure.reaction_time_difference_minimum_valid_trials` default is 3 and is explicitly provisional; it is not shared with the anomaly-screen minimum. Missing, ambiguous, invalid, incorrect, unknown-correctness and excluded Target records remain auditable; either group below its minimum returns `INSUFFICIENT_DATA`. Recognition requires the caller to supply the participant ID matching the P300 arrays; since those arrays carry no identity, alignment remains a caller assertion. Only `DETECTED` can set `investigation_required`, subject to `countermeasure.deception_flag_on_detection`; the P300 statistic is unchanged. Protocol-owner approval is still required for the meaning of “initial,” trial boundaries, group comparison, median aggregation, absolute difference, known-correct-only policy, minimum count, and missing-data semantics. ERP Core supplies technical event-pairing development evidence only. Task 18 is unchanged; the 0.99 threshold remains exclusive to the Part 1 Irrelevance bootstrap check. No RT bootstrap is added. See [the Task 25 RT development review](reviews/TASK_25_ERP_CORE_RT_DEVELOPMENT.md) for ERP Core limits and findings.
The Imprint package provides validated Recording/event/source contracts, seeded synthetic EEG/P300 generation, processing modules, P300 measurement, data preparation, bootstrap, and participant analysis/report/evaluation APIs. Task 26–28 are implemented in `analysis/pipeline.py`, `reporting/participant.py`, and `evaluation/study.py`; focused suites pass (45, 9, and 15 tests). `analysis/results.py` restores the `CheckStatus` enum and RT result fields needed by recognition. The 800-person notebook calls the Task 26 pipeline and persists generated recordings for reuse.

### Run the 800-participant workflow notebook

Open `notebooks/Imprint_800_Participant_Workflow.ipynb` in Jupyter and run all cells. The notebook uses the reusable `ParticipantAnalysisPipeline` for all 800 participants (200 in each simulated condition). The first run creates `notebooks/data/imprint_800_participant_cohort.json`; later runs load the same IDs and assignments. Paths are anchored to the repository, not the Jupyter working directory.

Each generated recording is saved as a compressed `.npz` under `notebooks/data/recordings/`. The current 800-recording float64 signal arrays alone are about 14.3 GiB before compression; check free space and use the manifest for the actual size. Each file contains a JSON descriptor for channels, events and source metadata. The cache uses `allow_pickle=False`, a signal checksum, an opaque fingerprint of config/cohort assignment/seed/simulation revision, and atomic writes. A manifest is updated after each participant, so an interrupted generation resumes from valid entries. The notebook keeps only the current participant's EEG and full analysis result in RAM, then releases them. It writes a full Task 27 report per participant and an append-only run-record JSONL file. Task 28 reads the reports back into lightweight outcome records; all 800 full analysis results are not accumulated in memory. On subsequent runs, the notebook reuses matching recordings, reruns the analysis, and writes a new folder under `notebooks/data/pipeline_runs/` containing effective config, participant reports, run records, and evaluation summaries. These generated directories are git-ignored. The cohort JSON is the separate truth store; recordings and participant reports do not contain condition fields. To intentionally start a new cohort, archive both the cohort file and the recordings directory. If the saved IDs/counts do not match the design, the notebook stops rather than silently replacing participants.

The saved 800-person rerun (`pipeline_runs/20261208T105236Z-b4938084/`) predates the current pipeline change. It reused all recordings and produced 384,000 eligible negative blink classifications, with no unusable trials and no Task 24 triggers. Its historical binary results were TP 182, FN 12, FP 25, TN 168; 13 of 400 binary cases were inconclusive; conclusive coverage was 96.75%, accuracy 90.44%, precision 87.92%, recall/sensitivity 93.81%, specificity 87.05%, and F1 90.77%. Those results do not describe the current pipeline, which was rebuilt since. No blink-positive waveforms are generated, and the synthetic `EYE_VERTICAL` channel is not a confirmed hardware montage. The controlled, condition-independent Fz burst on 10 events per participant exercises artifact rejection; it is not a blink model. `recording_quality=True` is an explicit synthetic-run input, not a learned quality estimate.

### Run the reusable 600-participant workflow notebook

Open `notebooks/Imprint_600_Participant_Reusable_Workflow.ipynb` and run its cells. It creates a new balanced cohort of 600 participants: 150 each KNOWS, DOES_NOT_KNOW, COUNTERMEASURES, and INATTENTIVE. It does not assign `DELIBERATE_PROBE_BLINKERS`, and it does not use the calibration recording. The condition-independent 12 Hz Fz bursts remain only as an artifact-rejection stressor.

The notebook stores the cohort, checksummed compressed recordings, cache manifest, full participant reports, run records, and study/classification summaries under `notebooks/data/600_participant_workflow/`. It generates or reads one Recording at a time, never loads the cohort's EEG arrays together, and reruns analysis from disk on each run. Cache fingerprints include only recording-generation settings and a simulation revision, so analysis-only changes reuse the same EEG. Change the simulation revision when signal-generation logic changes. The KNOWS vs DOES_NOT_KNOW confusion metrics use 300 participants; COUNTERMEASURES and INATTENTIVE are summarized separately. The supplied recording-quality value remains `True`, not a signal-derived estimate.

The 2026-12-11 `without_replacement` baseline run created 600 recordings (10.32 GiB) and analyzed all participants. In the 300-person binary subset, 16 outcomes were inconclusive; among 284 conclusive cases, TP 133, TN 106, FP 35, FN 10, accuracy 84.15%, precision 79.17%, sensitivity 93.01%, specificity 75.18%, F1 85.53%, and conclusive coverage 94.67%.

The follow-up `with_replacement` run reused all 600 cached recordings. In the same binary subset, 28 outcomes were inconclusive; among 272 conclusive cases, TP 113, TN 119, FP 17, FN 23, accuracy 85.29%, precision 86.92%, sensitivity 83.09%, specificity 87.50%, false-positive rate 12.50%, false-negative rate 16.91%, F1 84.96%, and conclusive coverage 90.67%. Relative to the without-replacement run, this reduced false positives by 18 and increased false negatives by 13. This is a synthetic-only threshold tradeoff, not evidence of real-world accuracy or calibration. The effective configuration and metrics are saved under `notebooks/data/600_participant_workflow/pipeline_runs/20261211T035315Z-1d80314c/`.

These runs are older than the simulated blinks and the lower simulated noise. The current results are in [DEMO_PLAN.md](docs/progress/DEMO_PLAN.md#accuracy-results).
