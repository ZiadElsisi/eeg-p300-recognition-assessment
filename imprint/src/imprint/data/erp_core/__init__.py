"""Adapters for ERP Core datasets."""

from .reaction_time import parse_erp_core_p3_events
from .source import (
    AllStimuliMapping,
    ERPCoreEventSelection,
    ERPCoreSource,
    ERPCoreStimulusEvent,
    ERPCoreStimulusLabel,
    RawEEG,
    TargetOnlyMapping,
)

__all__ = [
    "AllStimuliMapping",
    "ERPCoreEventSelection",
    "ERPCoreSource",
    "ERPCoreStimulusEvent",
    "ERPCoreStimulusLabel",
    "RawEEG",
    "TargetOnlyMapping",
    "parse_erp_core_p3_events",
]
