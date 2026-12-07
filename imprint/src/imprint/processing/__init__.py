"""Source-independent EEG processing package."""

from .artifact_rejection import (
    ArtifactRejection,
    ArtifactRejectionResult,
    RejectedEpoch,
)
from .baseline import BaselineCorrection
from .epoching import EEGEpoching, EpochBatch
from .filtering import EEGFilter

__all__ = [
    "ArtifactRejection",
    "ArtifactRejectionResult",
    "RejectedEpoch",
    "BaselineCorrection",
    "EEGEpoching",
    "EpochBatch",
    "EEGFilter",
]
