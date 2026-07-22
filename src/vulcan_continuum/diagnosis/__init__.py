"""Diagnosis package: detector contracts, leakage, composition (DGN-002..006)."""

from vulcan_continuum.diagnosis.baseline import (
    BASELINE_DETECTOR_ID,
    BaselineEventTypeDetector,
)
from vulcan_continuum.diagnosis.composition import (
    DGN002_REQUIREMENT_ID,
    DGN003_REQUIREMENT_ID,
    DGN005_REQUIREMENT_ID,
    ComposableFailureRecord,
    DiagnosisExplanation,
    DiagnosisOntologyError,
    EpistemicState,
    InferredCause,
    ObservedFact,
    build_explanation,
    compose_failure_dimensions,
    explanation_payload,
    refuse_forced_known_class,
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
    "DGN002_REQUIREMENT_ID",
    "DGN003_REQUIREMENT_ID",
    "DGN005_REQUIREMENT_ID",
    "LEAKAGE_BANNED_KEYS",
    "BaselineEventTypeDetector",
    "CalibrationContext",
    "ComposableFailureRecord",
    "DetectorResult",
    "DiagnosisExplanation",
    "DiagnosisOntologyError",
    "EpistemicState",
    "InferredCause",
    "LabelLeakageError",
    "LocalizationRef",
    "ObservedFact",
    "assert_no_label_leakage",
    "build_explanation",
    "compose_failure_dimensions",
    "explanation_payload",
    "refuse_forced_known_class",
    "sanitize_detector_input",
]
