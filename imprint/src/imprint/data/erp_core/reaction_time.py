"""Development-only adapter for ERP Core P3 BIDS event TSV files."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import re

from imprint.analysis.reaction_time import ReactionTimeEvent, ReactionTimeEventKind
from imprint.core.value_validation import validate_observable_text


_REQUIRED_COLUMNS = {
    "onset", "duration", "sample", "trial_type", "stim_file", "value"
}


def parse_erp_core_p3_events(
    events_tsv: str | Path,
    *,
    participant_id: str,
    event_metadata_json: str | Path | None = None,
) -> tuple[ReactionTimeEvent, ...]:
    """Parse ERP Core P3 event rows into source-neutral typed events.

    This adapter is isolated under ``data.erp_core`` and is not used by the
    production Imprint event or recognition pipeline. The participant ID is
    supplied explicitly; event values and row identities are preserved.
    """
    if not isinstance(participant_id, str) or not participant_id.strip():
        raise ValueError("participant_id must be a non-empty string")
    validate_observable_text(participant_id, field="participant_id")

    path = Path(events_tsv)
    metadata_path = _resolve_event_metadata_path(path, event_metadata_json)
    event_levels = _load_event_levels(metadata_path) if metadata_path is not None else None
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        fieldnames = set(reader.fieldnames or ())
        missing = _REQUIRED_COLUMNS - fieldnames
        if missing:
            raise ValueError(f"ERP Core events TSV is missing columns: {sorted(missing)}")

        events = []
        for row_number, row in enumerate(reader, start=1):
            issues: list[str] = []
            onset_s = _parse_nonnegative_float(row.get("onset"), "onset", issues, timestamp=True)
            duration_s = _parse_nonnegative_float(row.get("duration"), "duration", issues)
            sample_index = _parse_sample(row.get("sample"), issues)
            trial_type = (row.get("trial_type") or "").strip()
            normalized_type = trial_type.casefold()
            if normalized_type == "stimulus":
                kind = ReactionTimeEventKind.STIMULUS
            elif normalized_type == "response":
                kind = ReactionTimeEventKind.RESPONSE
            else:
                kind = ReactionTimeEventKind.OTHER

            raw_value = (row.get("value") or "").strip()
            usable_value = None if raw_value.casefold() in {"", "n/a", "n/a ", "nan"} else raw_value
            stimulus_identity = usable_value if kind is ReactionTimeEventKind.STIMULUS else None
            response_identity = usable_value if kind is ReactionTimeEventKind.RESPONSE else None
            definition = event_levels.get(usable_value) if event_levels is not None and usable_value else None
            response_correct = None
            if kind is ReactionTimeEventKind.RESPONSE:
                if definition is None:
                    issues.append(
                        f"Unknown response code {response_identity!r}; correctness is unavailable "
                        "from the task events metadata."
                    )
                else:
                    normalized_definition = definition.casefold()
                    if re.search(r"\bincorrect\b|\berror\b", normalized_definition):
                        response_correct = False
                    elif re.search(r"\bcorrect\b", normalized_definition):
                        response_correct = True
                    else:
                        issues.append(
                            f"Response code {response_identity!r} has no correctness definition "
                            "in the task events metadata."
                        )
            if event_levels is not None and usable_value is not None and definition is None:
                issues.append(f"Event value {usable_value!r} is absent from task events metadata.")
            if definition is not None:
                normalized_definition = definition.casefold()
                row_says_stimulus = kind is ReactionTimeEventKind.STIMULUS
                metadata_says_response = (
                    "response" in normalized_definition
                    or "button press" in normalized_definition
                )
                metadata_says_stimulus = "stimulus onset" in normalized_definition
                if (
                    (row_says_stimulus and metadata_says_response)
                    or (kind is ReactionTimeEventKind.RESPONSE and metadata_says_stimulus)
                ):
                    issues.append("trial_type conflicts with task events metadata for this event value.")

            events.append(ReactionTimeEvent(
                participant_id=participant_id,
                event_id=f"{participant_id}:event-{row_number:06d}",
                event_kind=kind,
                onset_s=onset_s,
                duration_s=duration_s,
                sample_index=sample_index,
                trial_type=trial_type or "unknown",
                stimulus_identity=stimulus_identity,
                stim_file=(row.get("stim_file") or "").strip() or None,
                response_identity=response_identity,
                response_correct=response_correct,
                raw_value=raw_value,
                issues=tuple(issues),
            ))
    return tuple(events)


def _resolve_event_metadata_path(
    events_path: Path,
    explicit_path: str | Path | None,
) -> Path | None:
    if explicit_path is not None:
        path = Path(explicit_path)
        if not path.is_file():
            raise FileNotFoundError(f"ERP Core task events metadata not found: {path}")
        return path
    for directory in (events_path.parent, *events_path.parents):
        candidate = directory / "task-P3_events.json"
        if candidate.is_file():
            return candidate
    return None


def _load_event_levels(metadata_path: Path) -> dict[str, str]:
    try:
        with metadata_path.open("r", encoding="utf-8-sig") as stream:
            metadata = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to read ERP Core task events metadata {metadata_path}: {exc}") from exc
    try:
        raw_levels = metadata["value"]["Levels"]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            f"ERP Core task events metadata {metadata_path} must define value.Levels"
        ) from exc
    if not isinstance(raw_levels, dict) or any(
        not isinstance(code, str) or not isinstance(description, str)
        for code, description in raw_levels.items()
    ):
        raise ValueError("ERP Core task events metadata value.Levels must map strings to strings")
    return raw_levels


def _parse_nonnegative_float(
    raw: str | None,
    field: str,
    issues: list[str],
    *,
    timestamp: bool = False,
) -> float | None:
    issue_kind = "timestamp" if timestamp else "metadata"
    try:
        value = float(raw) if raw is not None else math.nan
    except (TypeError, ValueError):
        value = math.nan
    if not math.isfinite(value) or value < 0:
        issues.append(f"Invalid {issue_kind} {field}: {raw!r}.")
        return None
    return value


def _parse_sample(raw: str | None, issues: list[str]) -> int | None:
    try:
        value = int(raw) if raw is not None else -1
    except (TypeError, ValueError):
        value = -1
    if value < 0:
        issues.append(f"Invalid metadata sample: {raw!r}.")
        return None
    return value
