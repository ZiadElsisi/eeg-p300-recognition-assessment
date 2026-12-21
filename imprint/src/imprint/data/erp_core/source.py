"""ERP CORE (P3 task) source adapter.

``ERPCoreSource`` converts one ERP CORE participant into the shared, validated
``Recording``. It does not filter, epoch, resample, re-reference or analyse.

Observed dataset facts (from the IMPRINT-29 inspection, ``dataset_manifest.json``)
are written down below as explicit expectations. A participant that deviates
from them raises a domain error instead of being silently accepted. A test
compares these constants with the committed manifest so they cannot drift.

Event labels: ERP CORE is not a CIT dataset. The default mapping only converts
the documented P3 *target* stimulus to ``EventLabel.TARGET``; non-targets are not
mapped to PROBE or IRRELEVANCE and are reported in the recording metadata. Any
pseudo-Probe transformation (IMPRINT-31) must supply its own explicit mapping.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from imprint.core.events import EventLabel, StimulusEvent
from imprint.core.interfaces import DataSource
from imprint.core.recording import ChannelInfo, ChannelRole, Recording

# ----------------------------------------------------------------- expectations
TASK = "P3"
EXPECTED_SAMPLING_RATE_HZ = 1024.0
EXPECTED_SOURCE_UNIT = "microV"  # as stated in channels.tsv; stored as volts in Recording
EXPECTED_EEG_CHANNELS = (
    "FP1", "F3", "F7", "FC3", "C3", "C5", "P3", "P7", "P9", "PO7", "PO3", "O1", "Oz",
    "Pz", "CPz", "FP2", "Fz", "F4", "F8", "FC4", "FCz", "Cz", "C4", "C6", "P4", "P8",
    "P10", "PO8", "PO4", "O2",
)
EXPECTED_EOG_CHANNELS = ("HEOG_left", "HEOG_right", "VEOG_lower")
EXPECTED_CHANNELS = tuple((n, "EEG") for n in EXPECTED_EEG_CHANNELS) + tuple(
    (n, "EOG") for n in EXPECTED_EOG_CHANNELS
)
_ROLE_BY_TYPE = {"EEG": ChannelRole.BRAIN, "EOG": ChannelRole.EYE}

# Documented in task-P3_events.json: two digits = (block target letter, presented letter).
_LETTERS = {"1": "A", "2": "B", "3": "C", "4": "D", "5": "E"}
STIMULUS_CODES = tuple(f"{b}{p}" for b in _LETTERS for p in _LETTERS)
RESPONSE_CODES = ("201", "202")
_PARTICIPANT_RE = re.compile(r"^sub-[A-Za-z0-9]+$")


# ----------------------------------------------------------------------- errors
class ERPCoreSourceError(Exception):
    """Base class for ERP CORE adapter errors."""


class MissingAssetError(ERPCoreSourceError):
    """A required dataset file is missing or unreadable."""


class DatasetMismatchError(ERPCoreSourceError):
    """Observed files disagree with each other or with the documented expectations."""


class UnsupportedEventCodeError(ERPCoreSourceError):
    """An event code is not documented for the P3 task."""


# ------------------------------------------------------------- event vocabulary
@dataclass(frozen=True)
class StimulusCode:
    """Decoded documented stimulus code."""

    code: str
    block_target: str  # letter designated as target in this block
    presented: str  # letter shown on this trial

    @property
    def is_target(self) -> bool:
        return self.block_target == self.presented


def decode_stimulus_code(code: str) -> StimulusCode | None:
    """Return the decoded stimulus, or None if ``code`` is not a documented stimulus code."""
    if code not in STIMULUS_CODES:
        return None
    return StimulusCode(code, _LETTERS[code[0]], _LETTERS[code[1]])


class EventMapping(Protocol):
    """Explicit, named mapping from documented stimuli to the shared event labels."""

    name: str

    def label_for(self, stimulus: StimulusCode) -> EventLabel | None:
        """Return the label, or None when no scientifically justified mapping exists."""


@dataclass(frozen=True)
class TargetOnlyMapping:
    """Default: documented P3 target -> TARGET; everything else stays unmapped."""

    name: str = "p3_target_only"

    def label_for(self, stimulus: StimulusCode) -> EventLabel | None:
        return EventLabel.TARGET if stimulus.is_target else None


# ------------------------------------------------------------------ raw reading
@dataclass(frozen=True)
class RawEEG:
    """Minimal reader output (keeps MNE out of the adapter contract).

    ``data`` is in volts, shaped (channels, samples). ``annotations`` are
    (code, zero-based sample index) pairs in the same time base.
    """

    data: np.ndarray
    sampling_rate_hz: float
    channel_names: tuple[str, ...]
    annotations: tuple[tuple[str, int], ...]


def read_raw_with_mne(set_path: Path) -> RawEEG:
    """Load an EEGLAB .set/.fdt with MNE (data in volts by MNE convention)."""
    import mne  # lazy: the module imports without MNE

    raw = mne.io.read_raw_eeglab(str(set_path), preload=True, verbose="ERROR")
    sfreq = float(raw.info["sfreq"])
    annotations = tuple(
        (str(desc), int(round(float(onset) * sfreq)) - int(raw.first_samp))
        for desc, onset in zip(raw.annotations.description, raw.annotations.onset)
    )
    return RawEEG(raw.get_data(), sfreq, tuple(raw.ch_names), annotations)


# -------------------------------------------------------------------- discovery
def discover_participants(dataset_root: str | Path) -> tuple[str, ...]:
    """Participant ids listed in participants.tsv (optional discovery capability)."""
    path = Path(dataset_root) / "participants.tsv"
    if not path.is_file():
        raise MissingAssetError(f"required file not found: {path}")
    with open(path, newline="", encoding="utf-8") as fh:
        ids = [row["participant_id"] for row in csv.DictReader(fh, delimiter="\t")]
    return tuple(sorted(ids))


# ----------------------------------------------------------------------- source
def _read_json(path: Path) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        raise MissingAssetError(f"cannot read {path}: {exc}") from exc


def _read_tsv(path: Path) -> list[dict]:
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh, delimiter="\t"))
    except OSError as exc:
        raise MissingAssetError(f"cannot read {path}: {exc}") from exc


class ERPCoreSource(DataSource):
    """Load one ERP CORE P3 participant as a validated ``Recording``."""

    def __init__(
        self,
        dataset_root: str | Path,
        participant_id: str,
        *,
        event_mapping: EventMapping | None = None,
        raw_reader: Callable[[Path], RawEEG] = read_raw_with_mne,
    ) -> None:
        if not isinstance(participant_id, str) or not _PARTICIPANT_RE.match(participant_id):
            raise ValueError(f"participant_id must look like 'sub-001'; got {participant_id!r}")
        self._root = Path(dataset_root)
        self._participant_id = participant_id
        self._mapping = event_mapping if event_mapping is not None else TargetOnlyMapping()
        self._raw_reader = raw_reader

    @property
    def participant_id(self) -> str:
        return self._participant_id

    # -- helpers ---------------------------------------------------------------
    def _file(self, suffix: str) -> Path:
        pid = self._participant_id
        path = self._root / pid / "eeg" / f"{pid}_task-{TASK}_{suffix}"
        if not path.is_file():
            raise MissingAssetError(f"required file not found: {path}")
        return path

    def _validate_sidecar(self, sidecar: dict) -> None:
        try:
            fs = float(sidecar.get("SamplingFrequency", -1))
        except (TypeError, ValueError):
            fs = None
        if fs != EXPECTED_SAMPLING_RATE_HZ:
            raise DatasetMismatchError(
                f"{self._participant_id}: sidecar SamplingFrequency "
                f"{sidecar.get('SamplingFrequency')!r} != {EXPECTED_SAMPLING_RATE_HZ}"
            )
        if (sidecar.get("EEGChannelCount"), sidecar.get("EOGChannelCount")) != (
            len(EXPECTED_EEG_CHANNELS), len(EXPECTED_EOG_CHANNELS),
        ):
            raise DatasetMismatchError(f"{self._participant_id}: sidecar channel counts differ from expectations")

    def _validate_channels(self, rows: list[dict]) -> None:
        observed = tuple((r.get("name"), r.get("type")) for r in rows)
        if observed != EXPECTED_CHANNELS:
            raise DatasetMismatchError(f"{self._participant_id}: channels.tsv names/types/order differ from expectations")
        units = {r.get("units") for r in rows}
        if units != {EXPECTED_SOURCE_UNIT}:
            raise DatasetMismatchError(
                f"{self._participant_id}: channels.tsv units {sorted(map(str, units))} "
                f"!= {EXPECTED_SOURCE_UNIT!r}; refusing to guess the signal unit"
            )

    def _validate_raw(self, raw: RawEEG, sidecar: dict) -> None:
        pid = self._participant_id
        if raw.sampling_rate_hz != EXPECTED_SAMPLING_RATE_HZ:
            raise DatasetMismatchError(f"{pid}: .set sampling rate {raw.sampling_rate_hz} != {EXPECTED_SAMPLING_RATE_HZ}")
        if raw.channel_names != tuple(n for n, _ in EXPECTED_CHANNELS):
            raise DatasetMismatchError(f"{pid}: .set channel names/order differ from channels.tsv")
        if raw.data.ndim != 2 or raw.data.shape[0] != len(EXPECTED_CHANNELS):
            raise DatasetMismatchError(f"{pid}: .set data shape {raw.data.shape} does not match {len(EXPECTED_CHANNELS)} channels")
        duration = sidecar.get("RecordingDuration")
        if duration is not None and abs(raw.data.shape[1] / raw.sampling_rate_hz - float(duration)) > 1.0:
            raise DatasetMismatchError(f"{pid}: .set duration differs from sidecar RecordingDuration by more than 1 s")

    def _parse_events(self, rows: list[dict]):
        """Return (all (code, zero-based sample) pairs, stimuli list, n_response)."""
        pairs, stimuli, n_response = [], [], 0
        for number, row in enumerate(rows, start=2):  # +1 header, 1-based file lines
            code = (row.get("value") or "").strip()
            try:
                sample = int(str(row.get("sample")).strip())
            except ValueError as exc:
                raise DatasetMismatchError(f"{self._participant_id}: events.tsv line {number}: bad sample {row.get('sample')!r}") from exc
            if sample < 1:
                raise DatasetMismatchError(f"{self._participant_id}: events.tsv line {number}: sample must be >= 1 (1-based)")
            index = sample - 1  # events.tsv sample is 1-based (observed: onset = (sample - 1) / fs)
            if code in RESPONSE_CODES:
                n_response += 1
            elif (decoded := decode_stimulus_code(code)) is not None:
                stimuli.append((index, decoded))
            else:
                raise UnsupportedEventCodeError(f"{self._participant_id}: events.tsv line {number}: undocumented event code {code!r}")
            pairs.append((code, index))
        stimulus_indices = [index for index, _ in stimuli]
        if stimulus_indices != sorted(stimulus_indices):
            raise DatasetMismatchError(f"{self._participant_id}: stimulus events are not in chronological order")

        return pairs, stimuli, n_response

    def _check_against_set(self, pairs, raw: RawEEG) -> None:
        documented = set(STIMULUS_CODES) | set(RESPONSE_CODES)
        in_set = sorted((idx, code) for code, idx in raw.annotations if code in documented)
        in_tsv = sorted((idx, code) for code, idx in pairs)
        if in_set != in_tsv:
            raise DatasetMismatchError(
                f"{self._participant_id}: events.tsv and .set annotations disagree "
                f"({len(in_tsv)} vs {len(in_set)} documented events, or different sample indices/codes)"
            )

    # -- DataSource ------------------------------------------------------------
    def _load(self) -> Recording:
        pid = self._participant_id
        sidecar = _read_json(self._file("eeg.json"))
        channel_rows = _read_tsv(self._file("channels.tsv"))
        event_rows = _read_tsv(self._file("events.tsv"))
        set_path = self._file("eeg.set")
        description = _read_json(self._root / "dataset_description.json")

        self._validate_sidecar(sidecar)
        self._validate_channels(channel_rows)
        try:
            raw = self._raw_reader(set_path)
        except ERPCoreSourceError:
            raise
        except Exception as exc:  # reader/library failures (missing .fdt, corrupt file, ...)
            raise MissingAssetError(f"{pid}: could not read {set_path.name}: {exc}") from exc
        self._validate_raw(raw, sidecar)

        pairs, stimuli, n_response = self._parse_events(event_rows)
        self._check_against_set(pairs, raw)

        fs = EXPECTED_SAMPLING_RATE_HZ
        events, unmapped = [], Counter()
        for trial_number, (index, stimulus) in enumerate(stimuli, start=1):
            label = self._mapping.label_for(stimulus)
            if label is None:
                unmapped[stimulus.code] += 1
                continue
            events.append(
                StimulusEvent(
                    participant_id=pid,
                    trial_id=f"{pid}-trial-{trial_number:03d}",  # numbered over all stimuli in the source
                    block_id=f"block-{stimulus.block_target}",
                    label=label,
                    onset_time_s=index / fs,
                    sample_index=index,
                )
            )

        channels = tuple(
            ChannelInfo(name, _ROLE_BY_TYPE[kind], unit="V") for name, kind in EXPECTED_CHANNELS
        )
        metadata = {
            "source": {
                "adapter": "ERPCoreSource",
                "dataset": description.get("Name"),
                "dataset_version": description.get("Version"),
                "dataset_doi": description.get("DatasetDOI"),
                "bids_version": description.get("BIDSVersion"),
                "task": TASK,
                "participant_id": pid,
            },
            "acquisition": {
                "manufacturer": sidecar.get("Manufacturer"),
                "device_model": sidecar.get("ManufacturersModelName"),
                "eeg_reference": sidecar.get("EEGReference"),  # as stated in the sidecar
                "power_line_frequency_hz": sidecar.get("PowerLineFrequency"),
                "electrode_placement": sidecar.get("EEGPlacementScheme"),
                "software_filters": sidecar.get("SoftwareFilters"),
            },
            "signal": {
                "source_unit": EXPECTED_SOURCE_UNIT,
                "stored_unit": "V",
                "n_eeg_channels": len(EXPECTED_EEG_CHANNELS),
                "n_eog_channels": len(EXPECTED_EOG_CHANNELS),
                "eog_channels": EXPECTED_EOG_CHANNELS,
            },
            "events": {
                "mapping": self._mapping.name,
                "n_stimulus_events_in_source": len(stimuli),
                "n_events_in_recording": len(events),
                "n_unmapped_stimulus_events": sum(unmapped.values()),
                "unmapped_code_counts": dict(sorted(unmapped.items())),
                "n_response_events_in_source": n_response,
            },
        }
        return Recording(
            data=np.asarray(raw.data),
            sampling_rate_hz=fs,
            channels=channels,
            events=tuple(events),
            metadata=metadata,
        )
