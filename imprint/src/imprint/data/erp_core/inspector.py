"""IMPRINT-29: ERP CORE dataset inspector (P3 task).

Reads the BIDS metadata and the EEGLAB ``.set`` headers that are actually present
on disk and writes:

* ``dataset_manifest.json``            - machine readable manifest
* ``erp_core_dataset_inspection.md``   - human readable report

Nothing is assumed about the dataset. Every reported property comes from a file;
properties that cannot be verified (e.g. no ``.set``/``.fdt`` for a participant)
are reported as "not verified" instead of being filled in.

Usage:
    python inspector.py --root C:\\Datasets\\ERP_CORE --out-dir outputs
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Callable, Optional

TASK = "P3"
SIDECAR_KEYS = (
    "TaskName", "SamplingFrequency", "EEGReference", "EEGChannelCount",
    "EOGChannelCount", "EMGChannelCount", "ECGChannelCount", "MiscChannelCount",
    "RecordingDuration", "PowerLineFrequency", "SoftwareFilters", "Manufacturer",
    "ManufacturersModelName", "EEGPlacementScheme", "RecordingType",
)
ROOT_FILES = ("dataset_description.json", "participants.tsv", "participants.json")
EVENTS_COLUMNS = ("onset", "duration", "sample", "trial_type", "value")
MANIFEST_NAME = "dataset_manifest.json"
REPORT_NAME = "erp_core_dataset_inspection.md"


# --------------------------------------------------------------------------- io
def read_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_tsv(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def _num(value) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def mne_set_reader(set_path: Path) -> dict:
    """Read only the header/annotations of an EEGLAB .set (needs the .fdt next to it)."""
    import mne  # imported lazily so the rest of the module works without MNE

    raw = mne.io.read_raw_eeglab(str(set_path), preload=False, verbose="ERROR")
    return {
        "sfreq": float(raw.info["sfreq"]),
        "n_samples": int(raw.n_times),
        "ch_names": list(raw.ch_names),
        "ch_types": list(raw.get_channel_types()),
        "annotation_counts": dict(Counter(raw.annotations.description)),
    }


# ------------------------------------------------------------- documented codes
def documented_roles(events_json: dict) -> dict[str, str]:
    """Map every documented event code to target / non-target / response / other."""
    levels = events_json.get("value", {}).get("Levels", {})
    roles = {}
    for code, desc in levels.items():
        d = desc.lower()
        if d.startswith("stimulus onset"):
            if "(non-target" in d:
                roles[str(code)] = "non-target"
            elif "(target" in d:
                roles[str(code)] = "target"
            else:
                roles[str(code)] = "stimulus"
        elif d.startswith("response"):
            roles[str(code)] = "response"
        else:
            roles[str(code)] = "other"
    return roles


def documented_trial_count(events_json: dict) -> Optional[int]:
    text = events_json.get("value", {}).get("Description", "")
    m = re.search(r"completed (\d+) trials", text)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- per subject
def inspect_subject(root: Path, sub: str, task: str, roles: dict[str, str],
                    expected_trials: Optional[int],
                    set_reader: Callable[[Path], dict]) -> dict:
    eeg_dir = root / sub / "eeg"
    prefix = f"{sub}_task-{task}"
    names = {
        "set": f"{prefix}_eeg.set", "fdt": f"{prefix}_eeg.fdt",
        "eeg_json": f"{prefix}_eeg.json", "channels_tsv": f"{prefix}_channels.tsv",
        "events_tsv": f"{prefix}_events.tsv",
    }
    present = {k: (eeg_dir / v).is_file() for k, v in names.items()}
    rec = {"subject": sub, "files_present": present, "sidecar": None,
           "channels_tsv": None, "events_tsv": None, "set_header": None,
           "checks": {}, "issues": [], "warnings": []}
    missing = [names[k] for k, ok in present.items() if not ok]
    if missing:
        rec["issues"].append("missing files: " + ", ".join(missing))

    sidecar = None
    if present["eeg_json"]:

        try:
            sidecar = read_json(eeg_dir / names["eeg_json"])
            rec["sidecar"] = {k: sidecar.get(k) for k in SIDECAR_KEYS if k in sidecar}
        except (OSError, ValueError, AttributeError) as exc:
            sidecar = None
            rec["issues"].append(f"could not read eeg.json: {exc!r}")

    ch_names = ch_types = None
    if present["channels_tsv"]:
        _, rows = read_tsv(eeg_dir / names["channels_tsv"])
        ch_names = [r.get("name") for r in rows]
        ch_types = [r.get("type") for r in rows]
        rec["channels_tsv"] = {
            "n_channels": len(rows), "names": ch_names,
            "type_counts": dict(Counter(ch_types)),
            "units": sorted({r["units"] for r in rows if r.get("units")}),
        }

    tsv_counts = None
    if present["events_tsv"]:
        cols, rows = read_tsv(eeg_dir / names["events_tsv"])
        tsv_counts = Counter(r.get("value") or "" for r in rows)

        role_totals = Counter()
        for code, n in tsv_counts.items():
            role_totals[roles.get(code, "undocumented")] += n

        n_before = None
        responses_seen = 0
        for r in rows:
            role = roles.get(r.get("value"))
            if role in ("target", "non-target", "stimulus"):
                n_before = responses_seen
                break
            if role == "response":
                responses_seen += 1


        rec["events_tsv"] = {
            "columns": cols, "n_events": len(rows),
            "trial_type_counts": dict(Counter(r.get("trial_type") for r in rows)),
            "code_counts": dict(sorted(tsv_counts.items())),
            "n_stimulus": role_totals["target"] + role_totals["non-target"] + role_totals["stimulus"],
            "n_target": role_totals["target"], "n_non_target": role_totals["non-target"],
            "n_response": role_totals["response"],
            "n_correct_response": tsv_counts.get("201", 0),
            "n_error_response": tsv_counts.get("202", 0),
            "undocumented_codes": sorted(c for c in tsv_counts if c not in roles),
            "responses_before_first_stimulus": n_before,
        }
        missing_cols = [c for c in EVENTS_COLUMNS if c not in cols]
        if missing_cols:
            rec["issues"].append(f"events.tsv missing columns: {missing_cols}")
        if rec["events_tsv"]["undocumented_codes"]:
            rec["issues"].append("event codes not documented in task-P3_events.json: "
                                 f"{rec['events_tsv']['undocumented_codes']}")
        if expected_trials is not None and rec["events_tsv"]["n_stimulus"] != expected_trials:
            rec["warnings"].append(f"{rec['events_tsv']['n_stimulus']} stimulus events, "
                                   f"documentation says {expected_trials} trials")
        # onset (s) vs sample index, to document the indexing convention
        fs = _num(sidecar.get("SamplingFrequency")) if sidecar else None
        if fs:
            d1, d0 = [], []
            for r in rows:
                on, sm = _num(r.get("onset")), _num(r.get("sample"))
                if on is not None and sm is not None:
                    d1.append(abs(on - (sm - 1) / fs))
                    d0.append(abs(on - sm / fs))
            if d1:
                rec["events_tsv"]["onset_vs_sample_max_abs_diff_s"] = {
                    "onset=(sample-1)/fs": round(max(d1), 5), "onset=sample/fs": round(max(d0), 5)}

    if present["set"] and present["fdt"]:
        try:
            rec["set_header"] = set_reader(eeg_dir / names["set"])
        except Exception as exc:  # report, do not crash the whole run
            rec["issues"].append(f"could not read .set header: {exc!r}")
    hdr = rec["set_header"]

    checks = rec["checks"]
    if sidecar and ch_types is not None:
        checks["sidecar_EEGChannelCount_matches_channels_tsv"] = (
            sidecar.get("EEGChannelCount") == ch_types.count("EEG"))
        checks["sidecar_EOGChannelCount_matches_channels_tsv"] = (
            sidecar.get("EOGChannelCount") == ch_types.count("EOG"))
    if hdr:
        if sidecar:
            checks["set_sfreq_matches_sidecar"] = hdr["sfreq"] == _num(sidecar.get("SamplingFrequency"))
            dur = _num(sidecar.get("RecordingDuration"))
            checks["set_duration_matches_sidecar_within_1s"] = (
                None if dur is None else abs(hdr["n_samples"] / hdr["sfreq"] - dur) <= 1.0)
        if ch_names is not None:
            checks["set_channel_names_match_channels_tsv"] = hdr["ch_names"] == ch_names
            tsv_types = {n: t for n, t in zip(ch_names, ch_types)}
            mne_types = {n: t.upper() for n, t in zip(hdr["ch_names"], hdr["ch_types"])}
            if any(tsv_types.get(n) != mne_types[n] for n in mne_types if n in tsv_types):
                rec["warnings"].append(
                    "channel types read from .set by MNE differ from channels.tsv "
                    f"(MNE: {dict(Counter(hdr['ch_types']))}, tsv: {dict(Counter(ch_types))}); "
                    "use channels.tsv for EOG identification")
        if tsv_counts is not None:

            ann = {}
            for k, v in hdr["annotation_counts"].items():
                if k in roles or k in tsv_counts:
                    ann[k] = v
            tsv_nonempty = {k: v for k, v in tsv_counts.items() if k}
            checks["set_annotation_counts_match_events_tsv"] = (ann == tsv_nonempty)

            other = sorted(k for k in hdr["annotation_counts"] if k not in ann)
            if other:
                rec["warnings"].append(f"extra annotations in .set not in events.tsv: {other}")
    for name, ok in checks.items():
        if ok is False:
            rec["issues"].append(f"check failed: {name}")
    return rec


# -------------------------------------------------------------------- dataset
def _stats(values: list[float]) -> Optional[dict]:
    return None if not values else {"min": min(values), "max": max(values),
                                    "mean": round(statistics.mean(values), 2)}


def inspect_dataset(root: Path, task: str = TASK,
                    set_reader: Callable[[Path], dict] = mne_set_reader) -> dict:
    root = Path(root)
    for f in ROOT_FILES + (f"task-{task}_events.json",):
        if not (root / f).is_file():
            raise FileNotFoundError(f"required file not found: {root / f}")
    desc = read_json(root / "dataset_description.json")
    events_json = read_json(root / f"task-{task}_events.json")
    roles = documented_roles(events_json)
    expected_trials = documented_trial_count(events_json)

    p_cols, p_rows = read_tsv(root / "participants.tsv")
    p_json = read_json(root / "participants.json")
    ids_tsv = [r["participant_id"] for r in p_rows]
    ids_dir = sorted(p.name for p in root.glob("sub-*") if p.is_dir())
    ages = [a for a in (_num(r.get("age")) for r in p_rows) if a is not None]

    subjects = [inspect_subject(root, s, task, roles, expected_trials, set_reader)
                for s in sorted(set(ids_tsv) | set(ids_dir))]
    verified = [s for s in subjects if s["set_header"]]
    with_events = [s for s in subjects if s["events_tsv"]]

    def tally(values):
        return {str(k): v for k, v in sorted(Counter(values).items(), key=lambda kv: str(kv[0]))}

    ch_lists = Counter(tuple(s["channels_tsv"]["names"]) for s in subjects if s["channels_tsv"])
    observed = Counter()
    for s in with_events:
        observed.update(s["events_tsv"]["code_counts"])
    documented = set(roles)
    return {
        "dataset": {k: desc.get(k) for k in
                    ("Name", "BIDSVersion", "DatasetType", "Version", "DatasetDOI", "License")},
        "task": task,
        "scope": {
            "participants_in_participants_tsv": len(ids_tsv),
            "subject_directories": len(ids_dir),
            "ids_only_in_tsv": sorted(set(ids_tsv) - set(ids_dir)),
            "ids_only_in_directories": sorted(set(ids_dir) - set(ids_tsv)),
            "participants_with_metadata_files": len(with_events),
            "participants_with_eeg_verified_from_set": len(verified),
            "participants_without_eeg_files": [s["subject"] for s in subjects if not s["set_header"]],
        },
        "participants": {
            "columns_in_tsv": p_cols, "columns_documented_in_json": list(p_json),
            "columns_undocumented": [c for c in p_cols if c not in p_json],
            "age_years": _stats(ages), "sex": tally(r.get("sex") for r in p_rows),
            "handedness": tally(r.get("handedness") for r in p_rows),
        },
        "sampling_rate_hz": {
            "from_sidecars": tally(s["sidecar"].get("SamplingFrequency")
                                   for s in subjects if s["sidecar"]),
            "from_set_headers": tally(s["set_header"]["sfreq"] for s in verified),
        },
        "channels": {
            "n_distinct_channel_lists_in_channels_tsv": len(ch_lists),
            "channel_lists": [{"n_participants": n, "names": list(names)}
                              for names, n in ch_lists.most_common()],
            "type_counts_per_participant": tally(
                json.dumps(s["channels_tsv"]["type_counts"], sort_keys=True)
                for s in subjects if s["channels_tsv"]),
            "n_samples_from_set": _stats([s["set_header"]["n_samples"] for s in verified]),
        },
        "events": {
            "documented_codes": {c: roles[c] for c in sorted(roles)},
            "documented_trial_count": expected_trials,
            "observed_code_totals": dict(sorted(observed.items())),
            "observed_but_undocumented": sorted(c for c in observed if c not in documented),
            "documented_but_never_observed": sorted(documented - set(observed)),
            "n_stimulus_per_participant": _stats([s["events_tsv"]["n_stimulus"] for s in with_events]),
            "n_target_per_participant": _stats([s["events_tsv"]["n_target"] for s in with_events]),
            "n_response_per_participant": _stats([s["events_tsv"]["n_response"] for s in with_events]),
            "events_tsv_columns": tally(json.dumps(s["events_tsv"]["columns"]) for s in with_events),
        },
        "participants_with_issues": [s["subject"] for s in subjects if s["issues"]],
        "subjects": subjects,
    }


# --------------------------------------------------------------------- report
def render_report(m: dict) -> str:
    sc, ev, ch, sr, pa = m["scope"], m["events"], m["channels"], m["sampling_rate_hz"], m["participants"]
    n, nv = sc["participants_in_participants_tsv"], sc["participants_with_eeg_verified_from_set"]
    L = [f"# ERP CORE dataset inspection - task {m['task']}", "",
         "Generated by `inspector.py` from the files on disk. No value in this report is assumed.", "",
         "## Scope and verification level", "",
         f"- Dataset: {m['dataset']['Name']} (BIDS {m['dataset']['BIDSVersion']}, "
         f"version {m['dataset']['Version']}, DOI {m['dataset']['DatasetDOI']})",
         f"- Participants in participants.tsv: {n}; subject directories: {sc['subject_directories']}",
         f"- BIDS metadata (json/tsv) found for {sc['participants_with_metadata_files']} participants",
         f"- **EEG files (.set + .fdt) read for {nv} of {n} participants.** "
         "Properties of the remaining participants are taken from json/tsv only and are "
         "marked as not verified against the signal files."]
    if sc["participants_without_eeg_files"] and nv < n:
        L.append(f"- Without readable EEG files: {', '.join(sc['participants_without_eeg_files'])}")
    L += ["", "## Participants", "",
          f"- Columns in participants.tsv: {pa['columns_in_tsv']}",
          f"- Columns without documentation in participants.json: {pa['columns_undocumented'] or 'none'}",
          f"- Age (years): {pa['age_years']}", f"- Sex: {pa['sex']}", f"- Handedness: {pa['handedness']}",
          "", "## Sampling rate (Hz)", "",
          f"- Declared in eeg.json sidecars (participants per value): {sr['from_sidecars']}",
          f"- Read from .set headers (participants per value): {sr['from_set_headers'] or 'not verified'}",
          "", "## Channels", "",
          f"- Distinct channel lists in channels.tsv: {ch['n_distinct_channel_lists_in_channels_tsv']}",
          f"- Channel type counts (participants per pattern): {ch['type_counts_per_participant']}"]
    if ch["channel_lists"]:
        top = ch["channel_lists"][0]
        L.append(f"- Channel names ({top['n_participants']} participants): {', '.join(top['names'])}")
    L.append(f"- Samples per recording (from .set): {ch['n_samples_from_set'] or 'not verified'}")
    L += ["", "## Event codes", "",
          f"- Documented trial count: {ev['documented_trial_count']}",
          f"- Observed but undocumented codes: {ev['observed_but_undocumented'] or 'none'}",
          f"- Documented but never observed: {ev['documented_but_never_observed'] or 'none'}",
          f"- Stimulus events per participant: {ev['n_stimulus_per_participant']}",
          f"- Target stimuli per participant: {ev['n_target_per_participant']}",
          f"- Response events per participant: {ev['n_response_per_participant']}",
          f"- events.tsv column layouts: {ev['events_tsv_columns']}", "",
          "| code | role (documented) | total observed |", "|---|---|---|"]
    for code, role in ev["documented_codes"].items():
        L.append(f"| {code} | {role} | {ev['observed_code_totals'].get(code, 0)} |")
    L += ["", "## Per participant", "",
          "| subject | .set/.fdt | fs (set) | samples | channels | stimuli | targets | responses | issues |",
          "|---|---|---|---|---|---|---|---|---|"]
    for s in m["subjects"]:
        h, e = s["set_header"], s["events_tsv"]
        L.append(f"| {s['subject']} | {'yes' if h else 'no'} | {h['sfreq'] if h else '-'} | "
                 f"{h['n_samples'] if h else '-'} | {len(h['ch_names']) if h else '-'} | "
                 f"{e['n_stimulus'] if e else '-'} | {e['n_target'] if e else '-'} | "
                 f"{e['n_response'] if e else '-'} | {len(s['issues'])} |")
    flagged = [s for s in m["subjects"] if s["issues"] or s["warnings"]]
    if flagged:
        L += ["", "## Issues and warnings", ""]
        for s in flagged:
            L += [f"- **{s['subject']}**: " + "; ".join(
                [f"ISSUE {i}" for i in s["issues"]] + [f"warning {w}" for w in s["warnings"]])]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, type=Path, help="ERP_CORE BIDS root")
    ap.add_argument("--out-dir", type=Path, default=Path("."), help="where to write outputs")
    ap.add_argument("--task", default=TASK)
    args = ap.parse_args(argv)
    manifest = inspect_dataset(args.root, args.task)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    (args.out_dir / REPORT_NAME).write_text(render_report(manifest), encoding="utf-8")
    sc = manifest["scope"]
    print(f"EEG verified for {sc['participants_with_eeg_verified_from_set']} of "
          f"{sc['participants_in_participants_tsv']} participants; "
          f"{len(manifest['participants_with_issues'])} with issues. Wrote {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
