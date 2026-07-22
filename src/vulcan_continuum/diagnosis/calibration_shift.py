"""Detector calibration and selective risk under strata/shift (DGN-008)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

DGN008_REQUIREMENT_ID = "DGN-008"


class CalibrationShiftError(ValueError):
    """Raised when calibration/selective-risk evaluation is incomplete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = DGN008_REQUIREMENT_ID


@dataclass(frozen=True)
class CalibrationStratum:
    """One evaluation stratum for calibration / selective risk."""

    stratum_id: str
    features: Mapping[str, str] = field(default_factory=dict)
    sample_count: int = 0


@dataclass(frozen=True)
class CalibrationShiftPlan:
    """Declared plan to evaluate calibration by strata and under distribution shift."""

    detector_id: str
    strata: tuple[CalibrationStratum, ...]
    shift_conditions: tuple[str, ...]
    selective_risk_declared: bool
    requirement_id: str = DGN008_REQUIREMENT_ID


def require_calibration_by_strata(
    plan: CalibrationShiftPlan | None,
) -> dict[str, Any]:
    """DGN-008: refuse calibration claims without relevant strata."""
    if plan is None:
        raise CalibrationShiftError(
            "DGN-008 requires a calibration/shift evaluation plan",
            reason="missing_plan",
        )
    if not plan.detector_id.strip():
        raise CalibrationShiftError(
            "DGN-008 detector_id is required",
            reason="missing_detector",
        )
    if not plan.strata:
        raise CalibrationShiftError(
            "DGN-008 calibration MUST be evaluated by relevant strata",
            reason="missing_strata",
        )
    for stratum in plan.strata:
        if not stratum.stratum_id.strip():
            raise CalibrationShiftError(
                "DGN-008 stratum_id must be non-empty",
                reason="invalid_stratum",
            )
        if stratum.sample_count < 0:
            raise CalibrationShiftError(
                "DGN-008 stratum sample_count must be non-negative",
                reason="invalid_sample_count",
            )
    return {
        "requirement_id": DGN008_REQUIREMENT_ID,
        "detector_id": plan.detector_id,
        "strata_count": len(plan.strata),
        "stratum_ids": [s.stratum_id for s in plan.strata],
        "validated": True,
    }


def require_distribution_shift_evaluation(
    plan: CalibrationShiftPlan | None,
) -> dict[str, Any]:
    """DGN-008: refuse claims that omit distribution-shift evaluation."""
    base = require_calibration_by_strata(plan)
    assert plan is not None
    if not plan.shift_conditions:
        raise CalibrationShiftError(
            "DGN-008 calibration MUST be evaluated under distribution shift",
            reason="missing_shift_conditions",
        )
    cleaned = tuple(c.strip() for c in plan.shift_conditions if str(c).strip())
    if not cleaned:
        raise CalibrationShiftError(
            "DGN-008 shift_conditions must be non-empty after stripping",
            reason="missing_shift_conditions",
        )
    if not plan.selective_risk_declared:
        raise CalibrationShiftError(
            "DGN-008 selective risk MUST be declared for calibration evaluation",
            reason="missing_selective_risk",
        )
    return {
        **base,
        "shift_conditions": list(cleaned),
        "selective_risk_declared": True,
    }


def refuse_unstratified_calibration_claim(
    *,
    claimed_calibrated: bool,
    strata: Sequence[CalibrationStratum] | None,
) -> None:
    """DGN-008: fail closed when calibration is claimed without strata."""
    if claimed_calibrated and not strata:
        raise CalibrationShiftError(
            "DGN-008 refuses unstratified calibration claims",
            reason="unstratified_claim",
        )


def calibration_shift_payload(plan: CalibrationShiftPlan) -> dict[str, Any]:
    """Serialize a validated DGN-008 plan."""
    return require_distribution_shift_evaluation(plan)
