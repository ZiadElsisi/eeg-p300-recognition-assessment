"""Calibrated multichannel EOG regression on continuous recordings in volts."""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from weakref import ReferenceType, ref

import numpy as np

from imprint.config.settings import ImprintConfig
from imprint.core import ChannelInfo, ChannelRole, Recording


class EOGRegressionUnavailable(ValueError):
    """The recording or configuration cannot support this correction."""


def _digest(data: np.ndarray) -> bytes:
    """Fingerprint of the signal values, used to recognise a copy of the calibration data."""
    return sha256(np.ascontiguousarray(data)).digest()


def _identity(recording: Recording) -> tuple[str, str, str | None]:
    """Return the single participant and session identity, or raise if it is ambiguous."""
    # Participant: named in the metadata and/or by the events; everything must agree on one person.
    participants = {event.participant_id for event in recording.events}
    participant = recording.metadata.get("participant_id")
    if participant is not None:
        if not isinstance(participant, str) or not participant.strip():
            raise ValueError("Invalid participant_id")
        participants.add(participant)
    if len(participants) != 1:
        raise ValueError("A single identifiable participant is required")

    # Session: an explicit session_id, otherwise the acquisition recording_id stands in for it.
    recording_id = recording.metadata.get("recording_id")
    session = recording.metadata.get("session_id", recording_id)
    if recording_id is not None and (not isinstance(recording_id, str) or not recording_id.strip()):
        raise ValueError("Invalid recording_id")
    if not isinstance(session, str) or not session.strip():
        raise ValueError("A session_id or acquisition recording_id is required")
    return participants.pop(), session, recording_id


def _indices(channels: tuple[ChannelInfo, ...], role: ChannelRole) -> list[int]:
    """Row numbers of all channels with this role; raises if there are none."""
    indices = [i for i, channel in enumerate(channels) if channel.role is role]
    if not indices:
        raise EOGRegressionUnavailable(f"No {role.value} channels available")
    return indices


def _signals(recording: Recording, indices: list[int]) -> np.ndarray:
    """Return selected channels as (samples, channels) float64 after signal validation."""
    if not np.isfinite(recording.data).all():
        raise ValueError("Recording contains non-finite data")
    eyes = recording.data[indices].astype(np.float64).T
    if np.any(np.all(eyes == eyes[0], axis=0)):
        raise EOGRegressionUnavailable("Constant EOG predictor")
    return eyes


def _fit_slopes(
    eyes: np.ndarray, brain: np.ndarray, n_samples: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Fit centered least-squares EOG slopes for each brain channel.

    Return the slopes, EOG mean, and centering terms needed to apply the fit later.
    """
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        try:
            # Center relative to a sample so small variations survive a large DC offset.
            origin = eyes[0].copy()
            offsets = eyes - origin
            mean_offset = offsets.mean(axis=0)
            mean = origin + mean_offset
            centered_eyes = offsets - mean_offset
            brain_offsets = brain - brain[0]
            # Scale columns so the conditioning check measures collinearity.
            scale = np.max(np.abs(centered_eyes), axis=0)
            # Reject designs losing roughly half of float64's precision.
            cutoff = max(np.sqrt(np.finfo(float).eps), np.finfo(float).eps * n_samples)
            scaled_predictors = centered_eyes / scale
            centered_brain = brain_offsets - brain_offsets.mean(axis=0)
            slopes, _, rank, _ = np.linalg.lstsq(
                scaled_predictors, centered_brain, rcond=cutoff,
            )
            if rank != eyes.shape[1]:
                raise EOGRegressionUnavailable("Rank-deficient or ill-conditioned EOG predictors")
            slopes = slopes / scale[:, None]
        except (FloatingPointError, np.linalg.LinAlgError) as exc:
            raise EOGRegressionUnavailable("Numerically unstable calibration") from exc
    if not np.isfinite(slopes).all():
        raise EOGRegressionUnavailable("Non-finite fitted coefficients")
    return slopes, mean, origin, mean_offset


@dataclass(frozen=True, eq=False)
class EOGRegression:
    """Slopes in V/V, indexed by EYE then BRAIN in calibration channel order.

    Fit only on explicitly permitted calibration samples from this session.
    Linear regression can remove genuine neural activity correlated with EOG.
    A fit estimates association, with no blink detection or causal attribution.
    """

    coefficients: np.ndarray
    eog_mean: np.ndarray
    channels: tuple[ChannelInfo, ...]
    sampling_rate_hz: float
    sample_count: int
    participant_id: str
    session_id: str
    calibration_recording_id: str | None
    _calibration_data: ReferenceType[np.ndarray] = field(repr=False)
    _calibration_digest: bytes = field(repr=False)
    _explicit_session: bool = field(repr=False)
    _eog_origin: np.ndarray = field(repr=False)
    _mean_offset: np.ndarray = field(repr=False)

    @classmethod
    def fit(cls, calibration_recording: Recording, *, config: ImprintConfig) -> EOGRegression:
        """Estimate centered least-squares slopes on caller-selected calibration."""
        if not isinstance(config, ImprintConfig) or not isinstance(calibration_recording, Recording):
            raise TypeError("fit requires a Recording and a validated ImprintConfig")
        if not config.blink_correction.use_eye_channels:
            raise EOGRegressionUnavailable("EOG use is disabled by configuration")
        recording = calibration_recording

        # Read the EOG (predictor) and brain (target) channels and check there is enough data.
        eye_rows = _indices(recording.channels, ChannelRole.EYE)
        brain_rows = _indices(recording.channels, ChannelRole.BRAIN)
        eyes = _signals(recording, eye_rows)
        brain = recording.data[brain_rows].astype(np.float64).T
        if recording.n_samples <= eyes.shape[1] + 1:
            raise EOGRegressionUnavailable("Insufficient samples for slopes, intercept and residual")
        participant, session, recording_id = _identity(recording)

        # Fit, then lock the arrays so the fitted parameters cannot be changed afterwards.
        slopes, mean, origin, mean_offset = _fit_slopes(eyes, brain, recording.n_samples)
        for array in (slopes, mean, origin, mean_offset):
            array.setflags(write=False)

        return cls(
            coefficients=slopes,
            eog_mean=mean,
            channels=recording.channels,
            sampling_rate_hz=recording.sampling_rate_hz,
            sample_count=recording.n_samples,
            participant_id=participant,
            session_id=session,
            calibration_recording_id=recording_id,
            _calibration_data=ref(recording.data),
            _calibration_digest=_digest(recording.data),
            _explicit_session="session_id" in recording.metadata,
            _eog_origin=origin,
            _mean_offset=mean_offset,
        )

    def _same_session(self, recording: Recording, session: str, recording_id: str | None) -> bool:
        if self._explicit_session and "session_id" in recording.metadata:
            return self.session_id == session
        # Without two session IDs, only shared acquisition identity is evidence.
        return recording_id is not None and recording_id == self.calibration_recording_id

    def _is_calibration_data(
        self, recording: Recording, recording_id: str | None
    ) -> bool:
        """Check recording ID, shared memory, and digest for calibration reuse."""
        if recording_id is not None and recording_id == self.calibration_recording_id:
            return True
        calibration_data = self._calibration_data()
        if calibration_data is not None and np.shares_memory(recording.data, calibration_data):
            return True
        if recording.n_samples != self.sample_count:
            return False
        return _digest(recording.data) == self._calibration_digest

    def transform(self, recording: Recording, *, allow_calibration_recording: bool = False) -> Recording:
        """Subtract the centered EOG prediction using only fitted parameters.

        Explicit opt-in is required for shared acquisition IDs, overlapping
        arrays or a copy of the calibration data. The caller must track sample
        provenance across independently transformed or relabelled recordings.
        """
        if not isinstance(recording, Recording) or not isinstance(allow_calibration_recording, bool):
            raise TypeError("transform requires a Recording and a boolean calibration opt-in")
        eye_rows = _indices(recording.channels, ChannelRole.EYE)
        brain_rows = _indices(recording.channels, ChannelRole.BRAIN)

        # Check 1: same participant and session as the calibration.
        participant, session, recording_id = _identity(recording)
        same_session = self._same_session(recording, session, recording_id)
        if participant != self.participant_id or not same_session:
            raise ValueError("Calibration and target participant/session must match")
        # Check 2: same channel layout and sampling rate.
        if recording.channels != self.channels or recording.sampling_rate_hz != self.sampling_rate_hz:
            raise ValueError("Calibration and target channel layout and sampling rate must match")
        # Check 3: not the calibration data itself, unless the caller opted in.
        if not allow_calibration_recording and self._is_calibration_data(recording, recording_id):
            raise ValueError("Applying to calibration data requires allow_calibration_recording=True")

        # Subtract the predicted EOG contribution from every brain channel.
        eyes = _signals(recording, eye_rows)
        corrected = recording.data.astype(np.result_type(recording.data.dtype, np.float64), copy=True)
        # Large integer ADC values may not be representable in the output dtype.
        if np.issubdtype(recording.data.dtype, np.integer) and not np.array_equal(
            corrected.astype(recording.data.dtype), recording.data
        ):
            raise ValueError("Recording cannot be represented losslessly in floating point")
        with np.errstate(over="raise", invalid="raise"):
            try:
                centered = (eyes - self._eog_origin) - self._mean_offset
                predicted_brain_artifact = (centered @ self.coefficients).T
                corrected[brain_rows] -= predicted_brain_artifact
            except FloatingPointError as exc:
                raise EOGRegressionUnavailable("Numerically unstable EOG correction") from exc
        return Recording(
            corrected,
            recording.sampling_rate_hz,
            recording.channels,
            recording.events,
            recording.metadata,
        )
