"""Adversarial/unknown telemetry safe abstention (DGN-010)."""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.diagnosis.types import CalibrationContext, DetectorResult

DGN010_REQUIREMENT_ID = "DGN-010"


class TelemetryIntegrityError(ValueError):
    """Raised when telemetry integrity cannot be established (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = DGN010_REQUIREMENT_ID


class TelemetryIntegrity(str, Enum):
    """Declared integrity level for incoming telemetry."""

    TRUSTED = "trusted"
    UNKNOWN = "unknown"
    ADVERSARIAL = "adversarial"
    MANIPULATED = "manipulated"


_ADVERSARIAL_MARKERS: frozenset[str] = frozenset(
    {
        "adversarial",
        "manipulated",
        "tampered",
        "poisoned",
        "injected",
    }
)


def classify_telemetry_integrity(
    telemetry: Mapping[str, Any] | None,
) -> TelemetryIntegrity:
    """Classify telemetry integrity from explicit markers or absence.

    DGN-010 harden: unmarked / empty telemetry MUST NOT default to TRUSTED.
    Only an explicit ``integrity: trusted`` mark is treated as trusted; all
    other unmarked inputs fail closed to UNKNOWN (safe abstention).
    """
    if telemetry is None or not telemetry:
        return TelemetryIntegrity.UNKNOWN
    declared = str(telemetry.get("integrity", "")).strip().lower()
    if declared in {m.value for m in TelemetryIntegrity}:
        return TelemetryIntegrity(declared)
    flags = telemetry.get("flags", ())
    if isinstance(flags, (list, tuple, set)):
        lowered = {str(f).strip().lower() for f in flags}
        if lowered & _ADVERSARIAL_MARKERS:
            return TelemetryIntegrity.ADVERSARIAL
    source = str(telemetry.get("source", "")).strip().lower()
    if source in _ADVERSARIAL_MARKERS:
        return TelemetryIntegrity.ADVERSARIAL
    # Fail closed: presence of data without an explicit integrity mark is UNKNOWN.
    return TelemetryIntegrity.UNKNOWN


def require_safe_abstention_for_untrusted_telemetry(
  integrity: TelemetryIntegrity | str,
) -> dict[str, Any] | None:
    """DGN-010: unknown/adversarial telemetry MUST abstain or bound behavior."""
    state = (
        integrity
        if isinstance(integrity, TelemetryIntegrity)
        else TelemetryIntegrity(str(integrity).strip().lower())
    )
    if state is TelemetryIntegrity.TRUSTED:
        return None
    return {
        "requirement_id": DGN010_REQUIREMENT_ID,
        "abstain": True,
        "integrity": state.value,
        "abstention_reason": f"telemetry_integrity_{state.value}",
        "bounded_behavior": True,
    }


def abstain_detector_for_untrusted_telemetry(
    *,
    detector_id: str,
    integrity: TelemetryIntegrity | str,
    evidence_span_ids: Sequence[str] = (),
) -> DetectorResult:
    """DGN-010: return abstaining detector result for untrusted telemetry."""
    abstention = require_safe_abstention_for_untrusted_telemetry(integrity)
    if abstention is None:
        raise TelemetryIntegrityError(
            "DGN-010 abstention helper requires non-trusted telemetry",
            reason="trusted_telemetry",
        )
    return DetectorResult(
        detector_id=detector_id,
        class_distribution={"unknown": 1.0},
        calibration=CalibrationContext(
            confidence=0.0,
            method="dgn010_integrity_abstention",
            notes=f"abstained due to {abstention['integrity']}",
        ),
        evidence_span_ids=tuple(evidence_span_ids),
        abstained=True,
        abstention_reason=str(abstention["abstention_reason"]),
    )


def evaluate_detector_with_telemetry_integrity(
    *,
    detector_id: str,
    integrity: TelemetryIntegrity | str,
    class_distribution: Mapping[str, float] | None = None,
    evidence_span_ids: Sequence[str] = (),
) -> DetectorResult:
    """DGN-010: gate detector output on telemetry integrity."""
    abstention = require_safe_abstention_for_untrusted_telemetry(integrity)
    if abstention is not None:
        return abstain_detector_for_untrusted_telemetry(
            detector_id=detector_id,
            integrity=integrity,
            evidence_span_ids=evidence_span_ids,
        )
    if not class_distribution:
        raise TelemetryIntegrityError(
            "DGN-010 trusted telemetry requires class_distribution",
            reason="missing_distribution",
        )
    return DetectorResult(
        detector_id=detector_id,
        class_distribution=dict(class_distribution),
        calibration=CalibrationContext(
            confidence=max(class_distribution.values()),
            method="trusted_telemetry",
        ),
        evidence_span_ids=tuple(evidence_span_ids),
        abstained=False,
    )
