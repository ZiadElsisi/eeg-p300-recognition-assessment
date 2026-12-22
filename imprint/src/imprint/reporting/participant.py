"""Generate and export participant analysis reports."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path

from imprint.analysis.results import ParticipantAnalysisResult


def _to_json_value(value):
    """Convert analysis objects into JSON-compatible values."""

    if isinstance(value, Enum):
        return value.value

    if is_dataclass(value):
        return _to_json_value(asdict(value))

    if isinstance(value, dict):
        converted = {}

        for key, item in value.items():
            converted[key] = _to_json_value(item)

        return converted

    if isinstance(value, (tuple, list)):
        converted = []

        for item in value:
            converted.append(_to_json_value(item))

        return converted

    return value


def generate_participant_report(
    result: ParticipantAnalysisResult,
) -> dict:
    """Generate a structured report from participant analysis."""

    if not isinstance(result, ParticipantAnalysisResult):
        raise TypeError(
            "result must be a ParticipantAnalysisResult instance"
        )

    recognition = result.recognition
    rejection = result.artifact_rejection

    artifact_report = None

    if rejection is not None:
        artifact_report = {
            "total_epochs": rejection.total_epochs,
            "accepted_count": rejection.accepted_count,
            "rejected_count": rejection.rejected_count,
            "rejected_fraction": rejection.rejected_fraction,
            "threshold_uv": rejection.threshold_uv,
            "poor_recording": rejection.poor_recording,
            "inconclusive_required": (
                rejection.inconclusive_required
            ),
            "rejected_epochs": _to_json_value(
                rejection.rejected
            ),
        }

    # Build the participant report
    report = {
        "schema_version": 1,

        "participant_id": result.participant_id,

        "recording_quality": result.recording_quality,

        "eog_regression_applied": (
            result.eog_regression_applied
        ),

        "recognition": {
            "decision": _to_json_value(
                recognition.result
            ),
            "recognition_rate": recognition.recognition_rate,
            "threshold": recognition.threshold,
            "total_rounds": recognition.total_rounds,
            "investigation_required": (
                recognition.investigation_required
            ),
            "checks": _to_json_value(
                recognition.checks_dict
            ),
        },

        "p300": {
            "signal_unit": "V",
            "valid_measurement_count": (
                result.valid_measurement_count
            ),
            "excluded_measurement_count": (
                result.excluded_measurement_count
            ),
            "measurements": _to_json_value(
                result.p300_measurements.measurements
            ),
            "exclusions": _to_json_value(
                result.p300_measurements.exclusions
            ),
        },

        "artifact_rejection": artifact_report,

        "blink_analysis": _to_json_value(
            result.blink_ratio_result
        ),

        "blink_countermeasure": _to_json_value(
            recognition.blink_countermeasure_result
        ),
    }

    return report


def save_participant_report(
    result: ParticipantAnalysisResult,
    output_path: str | Path,
) -> Path:
    """Save a participant report as a JSON file."""

    report = generate_participant_report(result)

    file_path = Path(output_path)

    json_content = json.dumps(
        report,
        indent=4,
        ensure_ascii=False,
        allow_nan=False,
    )

    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(json_content + "\n", encoding="utf-8")

    return file_path