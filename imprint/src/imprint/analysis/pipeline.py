"""Source-independent participant analysis pipeline."""

from __future__ import annotations

from numpy.random import Generator

from ..config.settings import ImprintConfig
from ..core.randomness import participant_rng
from ..core.recording import Recording
from ..processing.filtering import EEGFilter
from ..processing.epoching import EEGEpoching, EpochBatch
from ..processing.artifact_rejection import (
    ArtifactRejection,
    ArtifactRejectionResult,
)
from ..processing.baseline import BaselineCorrection
from ..processing.eog_regression import remove_eye_signal
from .blink_check import check_blinks
from .p300 import P300MeasurementSet, measure_p300
from .data_preparation import data_preparation
from .bootstrap import bootstrap, evaluate_bootstrap
from .recognition import (
    evaluate_attention,
    calculate_recognition_decision,
)
from .results import (
    BootstrapResult,
    CheckResult,
    ParticipantAnalysisResult,
    RecognitionResult,
)


class ParticipantAnalysisPipeline:
    """Coordinate processing and analysis for one recording."""

    def __init__(self, config: ImprintConfig) -> None:
        self.config = config

    def _seed_and_rng(self, participant_id: str, stream: str) -> tuple[int, Generator]:
        """Keep a separate reproducible random stream for each analysis step."""
        seed = self.config.reproducibility.default_seed
        return seed, participant_rng(seed, participant_id, stream)

    def preprocess(
        self,
        recording: Recording,
    ) -> ArtifactRejectionResult:
        """Filter, epoch and reject artifacts."""

        filtered = EEGFilter(self.config.filtering).transform(recording)

        epochs = EEGEpoching(self.config.epoching).transform(filtered)

        return ArtifactRejection(self.config).transform(epochs)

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

        corrected_epochs = BaselineCorrection(self.config.epoching).transform(epochs)

        return measure_p300(corrected_epochs, self.config)

    def measure(
        self,
        recording: Recording,
    ) -> P300MeasurementSet:
        """Preprocess and measure P300."""

        rejection = self.preprocess(recording)

        return self._measure_accepted_epochs(rejection.accepted)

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

        if len(probe_amplitudes) < self.config.bootstrap.minimum_probe_epochs:
            return None

        if not irrelevant_amplitudes:
            return None

        seed, rng = self._seed_and_rng(participant_id, "primary_bootstrap")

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

        seed, rng = self._seed_and_rng(participant_id, "attention")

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
        blink_check: CheckResult,
        participant_id: str,
        inconclusive_required: bool = False,
        require_complete_groups: bool = False,
    ) -> RecognitionResult:
        """Run the participant recognition decision."""

        seed, rng = self._seed_and_rng(participant_id, "recognition")

        return calculate_recognition_decision(
            probe_amplitudes=probe_amplitudes,
            irrelevant_amplitudes=irrelevant_amplitudes,
            irrelevant_dict=irrelevant_dict,
            target_amplitude=target_amplitudes,
            recording_quality=recording_quality,
            inconclusive_required=inconclusive_required,
            require_complete_groups=require_complete_groups,
            blink_check=blink_check,
            config=self.config,
            rng=rng,
            seed=seed,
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
        """Analyze one participant's recording.

        With a calibration recording from the same session, the eye
        signal is removed from the brain channels before processing.
        """

        # Validate participant identity and recording quality input
        self._validate_participant(recording, participant_id)

        if not isinstance(recording_quality, bool):
            raise TypeError("recording_quality must be a boolean")

        # Check blinks on the original recording
        blink_check = check_blinks(recording, self.config)

        # Apply EOG regression when calibration is available
        if calibration_recording is not None:
            recording = remove_eye_signal(
                recording,
                calibration_recording,
                self.config.eog_regression,
            )

        # Preprocess EEG and reject artifacts
        rejection = self.preprocess(recording)

        # Measure P300 using accepted epochs
        measurements = self._measure_accepted_epochs(
            rejection.accepted
        )

        # Group P300 amplitudes
        probe, target, irrelevant, irrelevant_dict = (
            self.prepare_amplitudes(measurements)
        )

        # Run recognition and all required checks
        recognition = self.run_recognition(
            probe_amplitudes=probe,
            irrelevant_amplitudes=irrelevant,
            irrelevant_dict=irrelevant_dict,
            target_amplitudes=target,
            recording_quality=recording_quality,
            inconclusive_required=rejection.inconclusive_required,
            require_complete_groups=True,
            blink_check=blink_check,
            participant_id=participant_id,
        )

        # Keep the original quality flag if the blink check
        # stops recognition before the quality check runs
        quality_check = recognition.checks_dict.get(
            "recording_quality_check"
        )

        if quality_check is not None:
            quality_passed = quality_check.passed
        else:
            quality_passed = recording_quality

        # Collect participant analysis results
        return ParticipantAnalysisResult(
            participant_id=participant_id,
            p300_measurements=measurements,
            recognition=recognition,
            artifact_rejection=rejection,
            recording_quality=quality_passed,
            eye_signal_removed=calibration_recording is not None,
        )
