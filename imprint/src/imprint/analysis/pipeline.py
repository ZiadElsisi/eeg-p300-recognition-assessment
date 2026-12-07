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
from ..processing.baseline import BaselineCorrection
from .p300 import P300MeasurementSet, measure_p300
from .data_preparation import data_preparation
from .bootstrap import bootstrap, evaluate_bootstrap
from .blink import BlinkRatioResult
from .results import (
    BootstrapResult,
    CheckResult,
    RecognitionResult,
)
from .recognition import (
    evaluate_attention,
    calculate_recognition_decision,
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

    def preprocess(
            self,
            recording: Recording,
    ) -> ArtifactRejectionResult:
        """Filter, epoch and reject EEG artifacts."""

        if not isinstance(recording, Recording):
            raise TypeError(
                "recording must be a Recording instance"
            )

        filtered = EEGFilter(
            self.config.filtering
        ).transform(recording)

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
    ) -> P300MeasurementSet:
        """Preprocess a recording and measure P300 amplitudes."""

        rejection = self.preprocess(recording)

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



