"""Remove the eye signal from the brain channels with linear regression (EOG regression)."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from ..config.settings import EogRegressionSettings, FilteringSettings
from ..core.recording import ChannelRole, Recording
from .filtering import EEGFilter

def _identity(recording: Recording) -> tuple[str, str]:
    """Return the participant and session that the recording belongs to."""
    participants = {event.participant_id for event in recording.events}
    if recording.metadata.get("participant_id") is not None:
        participants.add(recording.metadata["participant_id"])
    if len(participants) != 1:
        raise ValueError("EOG regression needs recordings that name one participant")
    session_id = recording.metadata.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("EOG regression needs recordings with a session_id")
    return participants.pop(), session_id


def _check_calibration(recording: Recording, calibration: Recording) -> None:
    """Require a separate calibration from the same participant, session and setup."""
    if _identity(recording) != _identity(calibration):
        raise ValueError("The calibration must come from the same participant and session")
    if (
        recording.channels != calibration.channels
        or recording.sampling_rate_hz != calibration.sampling_rate_hz
    ):
        raise ValueError("The calibration must have the same channels and sampling rate")

    recording_id = recording.metadata.get("recording_id")
    same_id = recording_id is not None and recording_id == calibration.metadata.get("recording_id")
    if (
        same_id ## The recoding samples shouldn't be the same
        or np.shares_memory(recording.data, calibration.data)
        or np.array_equal(recording.data, calibration.data)
    ):
        raise ValueError("The calibration must be a separate recording")



def _rows(recording: Recording, role: ChannelRole) -> list[int]:
    return [row for row, channel in enumerate(recording.channels) if channel.role is role]

def _slow_part(calibration: Recording, settings: EogRegressionSettings) -> np.ndarray:
    """Keep only the slow part of the calibration, where blinks are strong.

    Faster brain waves, such as alpha, can be mistaken for eye signal.
    """
    # Start every channel at zero, so a large constant offset does not hide small changes.
    data = calibration.data.astype(np.float64)
    from_zero = replace(calibration, data=data - data[:, :1])

    slow = FilteringSettings("butterworth", settings.learn_low_hz, settings.learn_high_hz, zero_phase=True)
    return EEGFilter(slow).transform(from_zero).data


def _fit_slopes(eyes: np.ndarray, brain: np.ndarray) -> np.ndarray:
    """Fit least-squares slopes, shaped (eye channels, brain channels)."""
    n_eyes, n_samples = eyes.shape
    centered_eyes = eyes - eyes.mean(axis=1, keepdims=True)
    centered_brain = brain - brain.mean(axis=1, keepdims=True)

    # With equal scales, a low rank means that the eye channels are too similar.
    scale = np.abs(centered_eyes).max(axis=1, keepdims=True)
    precision = np.finfo(np.float64).eps
    slopes, _, rank, _ = np.linalg.lstsq(
        (centered_eyes / scale).T,
        centered_brain.T,
        rcond=max(np.sqrt(precision), precision * n_samples),
    )
    if rank != n_eyes:
        raise ValueError("The calibration eye channels are too similar to separate")
    return slopes / scale


def remove_eye_signal(
    recording: Recording, calibration: Recording, settings: EogRegressionSettings
) -> Recording:
    """Return the recording with the eye signal subtracted from its brain channels.

    The calibration is a separate recording from the same session. It shows how
    strongly each eye channel reaches each brain channel. Only its slow part is used
    for learning; the full session signal is corrected. Eye channels, events and
    metadata stay the same. Real brain activity that resembles the eye signal is
    removed too.
    """
    _check_calibration(recording, calibration)
    eye_rows = _rows(recording, ChannelRole.EYE)
    brain_rows = _rows(recording, ChannelRole.BRAIN)
    if not eye_rows or not brain_rows:
        raise ValueError("EOG regression needs eye and brain channels")
    for source in (recording, calibration):
        if (np.ptp(source.data[eye_rows], axis=1) == 0).any():
            raise ValueError("An eye channel is constant, so it carries no eye signal")

    # Learn from the calibration how much of each eye channel reaches each brain channel.
    slow = _slow_part(calibration, settings)
    slopes = _fit_slopes(slow[eye_rows], slow[brain_rows])

    corrected = recording.data.astype(np.float64)

    # Subtract the average eye level of the calibration, so only eye changes remain.
    centered_eyes = corrected[eye_rows] - calibration.data[eye_rows].mean(axis=1, keepdims=True)

    # clean brain = recorded brain - (slope x eye signal), summed over all eye channels.
    # Example: slope 0.2 and a 100 uV blink -> subtract 20 uV from that brain channel.
    corrected[brain_rows] -= slopes.T @ centered_eyes
    return replace(recording, data=corrected)

