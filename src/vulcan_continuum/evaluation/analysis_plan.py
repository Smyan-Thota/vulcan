"""Declared analysis plan for multiple comparisons and adaptive stopping (EVL-008)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

EVL008_REQUIREMENT_ID = "EVL-008"


class AnalysisPlanError(ValueError):
    """Raised when analysis-plan invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL008_REQUIREMENT_ID


@dataclass(frozen=True)
class AnalysisPlan:
    """Preregistered analysis plan governing comparisons and stopping."""

    plan_id: str
    multiple_comparison_method: str | None = None
    adaptive_stopping_declared: bool = False
    adaptive_stopping_method: str | None = None
    family_wise_alpha: float | None = None
    comparison_count: int = 0
    requirement_id: str = EVL008_REQUIREMENT_ID
    extra: dict[str, Any] = field(default_factory=dict)


def refuse_undeclared_multiple_comparisons(
    *,
    comparison_count: int,
    multiple_comparison_method: str | None,
) -> None:
    """EVL-008: multiple comparisons MUST be governed by a declared plan."""
    if comparison_count > 1 and (
        multiple_comparison_method is None or not multiple_comparison_method.strip()
    ):
        raise AnalysisPlanError(
            "EVL-008 refuses undeclared multiple-comparison correction",
            reason="undeclared_multiple_comparisons",
        )


def refuse_undeclared_adaptive_stopping(
    *,
    adaptive_stopping_used: bool,
    adaptive_stopping_declared: bool,
    adaptive_stopping_method: str | None,
) -> None:
    """EVL-008: adaptive stopping MUST be declared in the analysis plan."""
    if adaptive_stopping_used and not adaptive_stopping_declared:
        raise AnalysisPlanError(
            "EVL-008 refuses adaptive stopping without declaration",
            reason="undeclared_adaptive_stopping",
        )
    if adaptive_stopping_declared and (
        adaptive_stopping_method is None or not adaptive_stopping_method.strip()
    ):
        raise AnalysisPlanError(
            "EVL-008 adaptive_stopping_method is required when declared",
            reason="missing_adaptive_stopping_method",
        )


def require_declared_analysis_plan(
    plan: AnalysisPlan | None,
    *,
    adaptive_stopping_used: bool = False,
) -> dict[str, Any]:
    """EVL-008: validate analysis plan for comparisons and adaptive stopping."""
    if plan is None:
        raise AnalysisPlanError(
            "EVL-008 requires a declared analysis plan",
            reason="missing_analysis_plan",
        )
    if not plan.plan_id.strip():
        raise AnalysisPlanError(
            "EVL-008 plan_id is required",
            reason="incomplete_analysis_plan",
        )
    if plan.comparison_count < 0:
        raise AnalysisPlanError(
            "EVL-008 comparison_count must be non-negative",
            reason="invalid_comparison_count",
        )
    refuse_undeclared_multiple_comparisons(
        comparison_count=plan.comparison_count,
        multiple_comparison_method=plan.multiple_comparison_method,
    )
    refuse_undeclared_adaptive_stopping(
        adaptive_stopping_used=adaptive_stopping_used,
        adaptive_stopping_declared=plan.adaptive_stopping_declared,
        adaptive_stopping_method=plan.adaptive_stopping_method,
    )
    if plan.family_wise_alpha is not None and not 0 < plan.family_wise_alpha <= 1:
        raise AnalysisPlanError(
            "EVL-008 family_wise_alpha must be in (0, 1]",
            reason="invalid_family_wise_alpha",
        )
    return {
        "requirement_id": EVL008_REQUIREMENT_ID,
        "plan_id": plan.plan_id,
        "multiple_comparison_method": plan.multiple_comparison_method,
        "adaptive_stopping_declared": plan.adaptive_stopping_declared,
        "comparison_count": plan.comparison_count,
        "declared": True,
    }
