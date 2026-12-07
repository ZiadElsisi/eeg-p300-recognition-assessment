"""Source-independent EEG processing package."""
from .blink_detection import BlinkEpochDetection, BlinkStatus, detect_blink_epoch

__all__ = ["BlinkEpochDetection", "BlinkStatus", "detect_blink_epoch"]
