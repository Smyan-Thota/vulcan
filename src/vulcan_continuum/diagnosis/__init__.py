"""Diagnosis package: detector contracts, leakage exclusion, baselines (DGN-004/006)."""

from vulcan_continuum.diagnosis.baseline import (
    BASELINE_DETECTOR_ID,
    BaselineEventTypeDetector,
)
from vulcan_continuum.diagnosis.leakage import (
    LEAKAGE_BANNED_KEYS,
    LabelLeakageError,
    assert_no_label_leakage,
    sanitize_detector_input,
)
from vulcan_continuum.diagnosis.types import (
    CalibrationContext,
    DetectorResult,
    LocalizationRef,
)

__all__ = [
    "BASELINE_DETECTOR_ID",
    "LEAKAGE_BANNED_KEYS",
    "BaselineEventTypeDetector",
    "CalibrationContext",
    "DetectorResult",
    "LabelLeakageError",
    "LocalizationRef",
    "assert_no_label_leakage",
    "sanitize_detector_input",
]
