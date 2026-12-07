# Imprint

Imprint is the P300 Concealed Information Test (CIT) sub-project in this repository. It uses the existing repository and Git history; it is not a duplicate of the legacy project or a nested Git repository.

## Project layout

```text
imprint/
├── configs/default.toml  Single default configuration source
├── src/imprint/
│   ├── config/           Typed settings and configuration loading
│   ├── core/             Shared Recording, event, and source contracts
│   ├── data/             Synthetic EEG and future ERP Core source
│   ├── processing/       Filtering, epoching, artifact rejection, baseline correction
│   ├── analysis/         Participant-level measurements and decisions
│   ├── evaluation/       Separate participant truth and synthetic profile orchestration
│   ├── reporting/        Reserved for future report APIs
│   └── notebooks/        Executed 800-person workflow and saved roster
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

Synthetic generation accepts a root `seed`; `SyntheticDataSource(..., seed=..., participant_id=...)` can override it per run. Named component, event, and current recognition-analysis streams are derived from stable stream IDs and a SHA-256 participant key, so repeating a participant/root-seed pair reproduces output and generating participants in a different order does not change their data. `Recording.metadata` stores the root seed, RNG strategy/stream provenance, effective configuration JSON and digest, and the realized duration/sample count. The effective configuration records a source-level seed override.

`[synthetic].duration_s` (10 seconds by default) is used for standalone generation without a schedule. Full experiment generation calls `generate_synthetic_cohort(config, cohort)`; it creates each participant's complete event schedule first, then `SyntheticDataSource` calculates duration from the latest actual onset. Every event has a `stimulus_id` distinct from its per-occurrence `trial_id`; scheduled IDs repeat for the configured presentations of the same item, allowing per-stimulus analysis. Direct event construction without an explicit stimulus ID falls back to its trial ID. The 2–3 second intervals are onset-to-onset, so picture duration is not added between trials. Recording length is the later of the configured initial lead-in and the final event onset plus the largest required margin: picture duration, the configured analysis epoch end, or (when enabled) the longer P300 support. This ensures the last event can be included in the current analysis pipeline. The provisional Gaussian has explicit finite support through four width SDs after its peak; latency jitter is clipped to three configured SDs. Samples are allocated as `ceil(duration_s * sampling_rate)` and the realized duration is `n_samples / sampling_rate`. The approximate 20-minute session value does not constrain recording length.

Background EEG generation remains separate from the optional synthetic P300 component. To add event-locked P300 waveforms, pass a `P300ResponseProfile` to `SyntheticDataSource` with the event tuple. The evaluation-only `generate_synthetic_cohort(config, cohort, events_by_participant=None)` helper can generate the session schedule itself or accept a supplied schedule, maps each cohort condition to a numeric profile, then calls the source; it returns ordinary `Recording` objects without condition fields or labels. The generator itself sees only that profile and the stimulus events. Each `P300Measurement` and `P300Exclusion` retains the event's `stimulus_id`; analysis data preparation uses it to group repeated Irrelevance amplitudes by picture identity. The Gaussian waveform, amplitudes, channel gains, timing support, and condition mapping are provisional simulation assumptions, not validated physiology. Probe/Irrelevance/Target event responses are supported. Filtering, epoching, configured peak-to-peak artifact rejection, baseline correction, configured-window P300 measurement, and the notebook-owned multi-participant workflow are applied. EOG/blink correction and learned signal-derived quality are not implemented. The separate 48-level background/noise/repetition grid and 800-person design shown in the study plan are also not implemented by this P300 task.

The package's evaluation helper retains provisional five-condition response mappings. The workflow notebook uses those mappings where appropriate and defines its requested Not Attending and repeated-item Countermeasures profiles explicitly.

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

Synthetic and P300 waveform values are provisional, not approved physiological parameters. Bootstrap uses without-replacement equal-count sampling. Recognition consumes measured P300 groups and a recording-quality flag; the notebook marks a recording poor only when artifact rejection removes every epoch, per the configured policy. The notebook inserts a controlled, condition-independent Fz burst into 10 of 480 events to demonstrate rejection. This is not an EOG/blink model. EOG/blink correction, reaction-time checks, and learned signal-derived quality are unimplemented. Standalone Task 26–28 pipeline/report/evaluation modules were removed; the notebook is the only current full workflow.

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

The Imprint package provides the validated Recording/event/source contracts, seeded synthetic EEG/P300 generation, processing modules, P300 measurement, data preparation, bootstrap, and participant recognition checks. Multi-participant orchestration is currently assembled only in the executed workflow notebook; standalone Task 26–28 orchestration/report/evaluation modules have been removed.

### Run the 800-participant workflow notebook

Open notebooks/Imprint_800_Participant_Workflow.ipynb in Jupyter and run all cells. The first run creates notebooks/data/imprint_800_participant_cohort.json; later runs load the same IDs and condition assignments. The path is anchored to the repository, not the Jupyter working directory. The notebook processes one full recording at a time and uses the saved cohort seed for participant-scoped signal streams.

The cohort JSON stores evaluation truth and remains separate from recordings and analysis inputs. To intentionally start a new cohort, preserve a copy and move or rename the existing JSON before running. If the saved IDs/counts do not match the notebook design, it stops rather than silently replacing participants.

The notebook displays group outcomes, rejection totals, false-positive/false-negative metrics, and actual checks for one participant per group. It applies configured artifact rejection before baseline correction and P300 measurement, and bypasses the removed Task 26–28 implementations. This synthetic walkthrough is not a validated real-world detector.
