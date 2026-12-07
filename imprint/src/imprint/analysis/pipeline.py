"""Source-independent participant analysis pipeline."""

from __future__ import annotations

import numpy as np
import hashlib
from ..config.settings import ImprintConfig
from ..core.recording import Recording
from ..processing.filtering import EEGFilter
from ..processing.epoching import EEGEpoching, EpochBatch
from ..processing.artifact_rejection import (
    ArtifactRejection,
    ArtifactRejectionResult,
)
from ..processing.eog_regression import EOGRegression
from ..processing.baseline import BaselineCorrection
from .p300 import P300MeasurementSet, measure_p300
from ..core.events import EventLabel
from .data_preparation import data_preparation
from .bootstrap import bootstrap, evaluate_bootstrap
from .blink import (
    BlinkRatioResult,
    CategoryBlinkRatio,
    EventBlinkResult,
    detect_event_locked_blinks,
)
from ..processing.blink_detection import BlinkStatus
from .results import (
    BootstrapResult,
    CheckResult,
    RecognitionResult,
)
from .recognition import (
    evaluate_attention,
    calculate_recognition_decision,
)
from .results import (
    ParticipantAnalysisResult,
    RecognitionDecision,
)

from .blink_countermeasure import (
    BlinkCountermeasureStatus,
    evaluate_blink_countermeasure,
)


class ParticipantAnalysisPipeline:
    """Coordinate processing and analysis for one recording."""

    def __init__(self, config: ImprintConfig) -> None:
        self.config = config

    def _create_participant_rng(
        self,
        participant_id: str,
        stream: str,
    ) -> np.random.Generator:
        """Create a reproducible participant-specific random stream."""

        if not isinstance(participant_id, str) or not participant_id.strip():
            raise ValueError("participant_id cannot be empty")

        seed = self.config.reproducibility.default_seed

        digest = hashlib.sha256(
            f"imprint.analysis.{stream}:{participant_id}".encode("utf-8")
        ).digest()

        participant_key = tuple(
            int.from_bytes(digest[i:i + 4], "little")
            for i in range(0, 16, 4)
        )

        seed_sequence = np.random.SeedSequence(
            seed,
            spawn_key=participant_key,
        )

        return np.random.default_rng(seed_sequence)

    def run_blink_detection(
        self,
        recording: Recording,
    ) -> BlinkRatioResult:
        """Evaluate blinks using the original recording."""

        if not isinstance(recording, Recording):
            raise TypeError(
                "recording must be a Recording instance"
            )

        settings = self.config.blink_correction
        channel_names = settings.eog_blink_channel_names

        reason = None

        if not recording.events:
            reason = "No stimulus events available."

        elif not settings.use_eye_channels:
            reason = "EOG blink detection is disabled."

        elif not channel_names:
            reason = "EOG blink montage is not configured."

        elif any(
            name not in recording.channel_names
            for name in channel_names
        ):
            reason = "Required EOG channels are unavailable."

        if reason is None:
            return detect_event_locked_blinks(
                recording,
                config=self.config,
            )

        event_results = tuple(
            EventBlinkResult(
                event=event,
                status=BlinkStatus.UNUSABLE,
                maximum_peak_to_peak_uv=None,
                windows_evaluated=0,
                reason=reason,
            )
            for event in recording.events
        )

        categories = tuple(
            CategoryBlinkRatio(
                category=label,
                blink_positive_epochs=0,
                blink_negative_epochs=0,
                unusable_epochs=sum(
                    event.label is label
                    for event in recording.events
                ),
                eligible_epochs=0,
                blink_proportion=None,
            )
            for label in EventLabel
        )

        return BlinkRatioResult(
            event_results=event_results,
            categories=categories,
            probe_minus_irrelevance_difference=None,
            absolute_probe_irrelevance_difference=None,
            threshold_uv=settings.eog_blink_peak_to_peak_threshold_uv,
            ratio_difference_threshold=settings.blink_ratio_difference_threshold,
        )

    def apply_eog_regression(
        self,
        recording: Recording,
        *,
        calibration_recording: Recording | None = None,
    ) -> Recording:
        """Apply EOG correction using separate calibration data."""

        if not isinstance(recording, Recording):
            raise TypeError(
                "recording must be a Recording instance"
            )

        if calibration_recording is None:
            return recording

        model = EOGRegression.fit(
            calibration_recording,
            config=self.config,
        )

        return model.transform(recording)

    def preprocess(
            self,
            recording: Recording,
            *,
            calibration_recording: Recording | None = None,
    ) -> ArtifactRejectionResult:
        """Correct, filter, epoch and reject EEG artifacts."""

        corrected_recording = self.apply_eog_regression(
            recording,
            calibration_recording=calibration_recording,
        )

        filtered = EEGFilter(
            self.config.filtering
        ).transform(corrected_recording)

        epochs = EEGEpoching(
            self.config.epoching
        ).transform(filtered)

        return ArtifactRejection(
            self.config
        ).transform(epochs)

    def _measure_accepted_epochs(
            self,
            epochs: EpochBatch,
    ) -> P300MeasurementSet:
        """Measure P300 using accepted epochs only."""

        if epochs.n_epochs == 0:
            return P300MeasurementSet(
                measurements=(),
                exclusions=(),
            )

        corrected_epochs = BaselineCorrection(
            self.config.epoching
        ).transform(epochs)

        return measure_p300(
            corrected_epochs,
            self.config,
        )

    def measure(
            self,
            recording: Recording,
            *,
            calibration_recording: Recording | None = None,
    ) -> P300MeasurementSet:
        """Preprocess a recording and measure P300 amplitudes."""

        rejection = self.preprocess(
            recording,
            calibration_recording=calibration_recording,
        )

        return self._measure_accepted_epochs(
            rejection.accepted
        )
    def prepare_amplitudes(
        self,
        measurements: P300MeasurementSet,
    ) -> tuple[
        list[float],
        list[float],
        list[float],
        dict[str, list[float]],
    ]:
        """Group P300 amplitudes by category and stimulus identity."""

        return data_preparation(measurements)

    def run_primary_bootstrap(
            self,
            probe_amplitudes: list[float],
            irrelevant_amplitudes: list[float],
            *,
            participant_id: str,
    ) -> BootstrapResult | None:
        """Run the primary recognition bootstrap."""

        if (
            len(probe_amplitudes)
            < self.config.bootstrap.minimum_probe_epochs
        ):
            return None

        if not irrelevant_amplitudes:
            return None

        seed = self.config.reproducibility.default_seed

        rng = self._create_participant_rng(
            participant_id,
            "primary_bootstrap",
        )

        return bootstrap(
            first_amplitudes=probe_amplitudes,
            second_amplitudes=irrelevant_amplitudes,
            first_group_name="probe",
            second_group_name="irrelevant",
            config=self.config,
            rng=rng,
            seed=seed,
        )

    def run_attention_check(
            self,
            target_amplitudes: list[float],
            irrelevant_amplitudes: list[float],
            *,
            participant_id: str,
    ) -> CheckResult:
        """Evaluate participant attention."""

        if not target_amplitudes or not irrelevant_amplitudes:
            return CheckResult(
                passed=False,
                measured_value=None,
                threshold=self.config.attention_evaluation.attention_threshold,
                reason="Insufficient data for attention evaluation.",
            )

        seed = self.config.reproducibility.default_seed
        rng = self._create_participant_rng(
            participant_id,
            "attention",
        )

        return evaluate_attention(
            target_amplitudes,
            irrelevant_amplitudes,
            config=self.config,
            rng=rng,
            seed=seed,
        )

    def run_recognition(
            self,
            probe_amplitudes: list[float],
            irrelevant_amplitudes: list[float],
            irrelevant_dict: dict[str, list[float]],
            target_amplitudes: list[float],
            recording_quality: bool,
            *,
            participant_id: str,
            blink_ratio_result: BlinkRatioResult,
    ) -> RecognitionResult:
        """Run the participant recognition decision."""

        seed = self.config.reproducibility.default_seed

        rng = self._create_participant_rng(
            participant_id,
            "recognition",
        )

        return calculate_recognition_decision(
            probe_amplitudes=probe_amplitudes,
            irrelevant_amplitudes=irrelevant_amplitudes,
            irrelevant_dict=irrelevant_dict,
            target_amplitude=target_amplitudes,
            recording_quality=recording_quality,
            config=self.config,
            rng=rng,
            seed=seed,
            blink_ratio_result=blink_ratio_result,
        )

    def _validate_participant(
        self,
        recording: Recording,
        participant_id: str,
    ) -> None:
        """Validate participant identity before analysis."""

        if not isinstance(recording, Recording):
            raise TypeError("recording must be a Recording instance")

        if not isinstance(participant_id, str) or not participant_id.strip():
            raise ValueError("participant_id cannot be empty")

        metadata_id = recording.metadata.get("participant_id")

        if metadata_id is not None and metadata_id != participant_id:
            raise ValueError(
                "Recording metadata belongs to a different participant."
            )

        for event in recording.events:
            if event.participant_id != participant_id:
                raise ValueError(
                    "Recording contains events from a different participant."
                )

    def analyze(
        self,
        recording: Recording,
        *,
        participant_id: str,
        recording_quality: bool,
        calibration_recording: Recording | None = None,
    ) -> ParticipantAnalysisResult:
        """Run the complete participant analysis workflow."""

        self._validate_participant(
            recording,
            participant_id,
        )

        if not isinstance(recording_quality, bool):
            raise TypeError("recording_quality must be a boolean")

        # Detect blinks using the original recording.
        blink_result = self.run_blink_detection(recording)

        # Preprocess EEG and retain artifact rejection records.
        rejection = self.preprocess(
            recording,
            calibration_recording=calibration_recording,
        )

        measurements = self._measure_accepted_epochs(
            rejection.accepted
        )

        # Group valid P300 amplitudes.
        probe, target, irrelevant, irrelevant_dict = (
            self.prepare_amplitudes(measurements)
        )

        quality_passed = (
            recording_quality
            and not rejection.inconclusive_required
        )

        # Protect the current recognition API from missing groups.
        missing_data = []

        if not probe:
            missing_data.append("No valid probe amplitudes.")

        if not target:
            missing_data.append("No valid target amplitudes.")

        if not irrelevant:
            missing_data.append("No valid irrelevant amplitudes.")

        if len(irrelevant_dict) < 2:
            missing_data.append(
                "Fewer than two irrelevant stimulus groups."
            )

        if rejection.inconclusive_required or missing_data:
            blink_check = evaluate_blink_countermeasure(
                blink_result,
                config=self.config,
            )

            decision = blink_check.recognition_decision

            if (
                rejection.inconclusive_required
                or blink_check.status
                is BlinkCountermeasureStatus.NOT_TRIGGERED
            ):
                decision = RecognitionDecision.INCONCLUSIVE

            checks = {
                "recording_quality_check": CheckResult(
                    passed=quality_passed,
                    measured_value=None,
                    threshold=None,
                    reason=(
                        "All epochs rejected."
                        if rejection.inconclusive_required
                        else f"Recording quality: {quality_passed}"
                    ),
                )
            }

            if missing_data:
                checks["p300_data_check"] = CheckResult(
                    passed=False,
                    measured_value=None,
                    threshold=None,
                    reason=" ".join(missing_data),
                )

            recognition = RecognitionResult(
                result=decision,
                checks_dict=checks,
                investigation_required=False,
                recognition_rate=None,
                total_rounds=None,
                threshold=None,
                blink_countermeasure_result=blink_check,
            )

        else:
            recognition = self.run_recognition(
                probe_amplitudes=probe,
                irrelevant_amplitudes=irrelevant,
                irrelevant_dict=irrelevant_dict,
                target_amplitudes=target,
                recording_quality=quality_passed,
                participant_id=participant_id,
                blink_ratio_result=blink_result,
            )

        return ParticipantAnalysisResult(
            participant_id=participant_id,
            p300_measurements=measurements,
            recognition=recognition,
            artifact_rejection=rejection,
            blink_ratio_result=blink_result,
            eog_regression_applied=calibration_recording is not None,
            recording_quality=quality_passed,
        )