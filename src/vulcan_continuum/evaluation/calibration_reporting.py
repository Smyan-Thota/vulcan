"""Separate reporting for calibration, discrimination, selective prediction, utility (EVL-010)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

EVL010_REQUIREMENT_ID = "EVL-010"


class CalibrationReportingError(ValueError):
    """Raised when model-evaluation dimensions are conflated (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL010_REQUIREMENT_ID


class ModelEvaluationDimension(str, Enum):
    """EVL-010 dimensions that MUST be reported separately."""

    CALIBRATION = "calibration"
    DISCRIMINATION = "discrimination"
    SELECTIVE_PREDICTION = "selective_prediction"
    DECISION_UTILITY = "decision_utility"


REQUIRED_MODEL_EVALUATION_DIMENSIONS: frozenset[ModelEvaluationDimension] = frozenset(
    ModelEvaluationDimension
)


@dataclass(frozen=True)
class DimensionReport:
    """One separately reported model-evaluation dimension."""

    dimension: ModelEvaluationDimension
    metric_name: str
    value: float | str
    uncertainty: str | None = None
    requirement_id: str = EVL010_REQUIREMENT_ID


def refuse_conflated_model_metrics(
    reports: Mapping[str, Any] | Sequence[DimensionReport] | None,
) -> None:
    """EVL-010: fail closed when dimensions are merged into a single composite."""
    if reports is None:
        raise CalibrationReportingError(
            "EVL-010 requires separate dimension reports",
            reason="missing_reports",
        )
    if isinstance(reports, Mapping):
        if "composite_score" in reports or "unified_metric" in reports:
            raise CalibrationReportingError(
                "EVL-010 refuses composite/unified model evaluation metrics",
                reason="conflated_dimensions",
            )
        keys = {str(k) for k in reports}
        if len(keys) == 1 and any(
            dim.value in keys for dim in REQUIRED_MODEL_EVALUATION_DIMENSIONS
        ):
            return
        if "all_dimensions" in keys or "combined" in keys:
            raise CalibrationReportingError(
                "EVL-010 refuses combined model evaluation reporting",
                reason="conflated_dimensions",
            )
        return

    present = {r.dimension for r in reports}
    if len(reports) == 1 and len(present) == 1:
        raise CalibrationReportingError(
            "EVL-010 requires all model evaluation dimensions reported separately",
            reason="incomplete_dimensions",
        )
    for report in reports:
        if not report.metric_name.strip():
            raise CalibrationReportingError(
                "EVL-010 metric_name is required per dimension",
                reason="incomplete_dimension_report",
            )


def require_separate_dimension_reports(
    reports: Sequence[DimensionReport] | None,
) -> dict[str, Any]:
    """EVL-010: calibration, discrimination, selective prediction, utility separate."""
    if reports is None or not reports:
        raise CalibrationReportingError(
            "EVL-010 requires separate dimension reports",
            reason="missing_reports",
        )
    refuse_conflated_model_metrics(reports)
    present = {r.dimension for r in reports}
    missing = sorted(d.value for d in REQUIRED_MODEL_EVALUATION_DIMENSIONS - present)
    if missing:
        raise CalibrationReportingError(
            "EVL-010 missing required dimension reports: " + ", ".join(missing),
            reason="incomplete_dimensions",
        )
    by_dim: dict[str, dict[str, Any]] = {}
    for report in reports:
        if report.dimension in {ModelEvaluationDimension(d) for d in by_dim}:
            raise CalibrationReportingError(
                f"EVL-010 duplicate dimension report: {report.dimension.value}",
                reason="duplicate_dimension",
            )
        if report.uncertainty is None or not str(report.uncertainty).strip():
            raise CalibrationReportingError(
                f"EVL-010 uncertainty required for {report.dimension.value}",
                reason="missing_uncertainty",
            )
        by_dim[report.dimension.value] = {
            "metric_name": report.metric_name,
            "value": report.value,
            "uncertainty": report.uncertainty,
        }
    return {
        "requirement_id": EVL010_REQUIREMENT_ID,
        "dimensions": by_dim,
        "separately_reported": True,
    }
