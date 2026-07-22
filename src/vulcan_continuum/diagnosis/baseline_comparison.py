"""Detector family vs non-model baseline comparison under shared budgets (DGN-012)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from vulcan_continuum.diagnosis.baseline import BASELINE_DETECTOR_ID

DGN012_REQUIREMENT_ID = "DGN-012"


class BaselineComparisonError(ValueError):
    """Raised when detector-family comparisons omit baselines (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = DGN012_REQUIREMENT_ID


@dataclass(frozen=True)
class DetectorFamilyResult:
    """One detector family result under a shared information/budget envelope."""

    family_id: str
    is_baseline: bool
    score: float | None = None
    abstained: bool = False
    info_tokens_used: int = 0
    budget_units_used: float = 0.0


@dataclass(frozen=True)
class SharedComparisonBudget:
    """Common information and compute/budget envelope for DGN-012 comparisons."""

    max_info_tokens: int
    max_budget_units: float
    shared_evidence_ids: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class DetectorFamilyComparison:
    """Comparison record requiring at least one non-model baseline family."""

    comparison_id: str
    budget: SharedComparisonBudget
    families: tuple[DetectorFamilyResult, ...]
    requirement_id: str = DGN012_REQUIREMENT_ID


def require_baseline_in_comparison(
    comparison: DetectorFamilyComparison | None,
) -> dict[str, Any]:
    """DGN-012: all detector families MUST be compared with simple non-model baselines."""
    if comparison is None:
        raise BaselineComparisonError(
            "DGN-012 requires a detector-family comparison record",
            reason="missing_comparison",
        )
    if not comparison.comparison_id.strip():
        raise BaselineComparisonError(
            "DGN-012 comparison_id is required",
            reason="missing_comparison_id",
        )
    if not comparison.families:
        raise BaselineComparisonError(
            "DGN-012 comparison requires at least one detector family",
            reason="empty_families",
        )
    baselines = [f for f in comparison.families if f.is_baseline]
    if not baselines:
        raise BaselineComparisonError(
            "DGN-012 requires a simple non-model baseline in the comparison",
            reason="missing_baseline",
        )
    non_baselines = [f for f in comparison.families if not f.is_baseline]
    if not non_baselines:
        raise BaselineComparisonError(
            "DGN-012 baseline-only comparison is incomplete; include a detector family",
            reason="missing_detector_family",
        )
    return {
        "requirement_id": DGN012_REQUIREMENT_ID,
        "comparison_id": comparison.comparison_id,
        "baseline_ids": [b.family_id for b in baselines],
        "detector_family_ids": [f.family_id for f in non_baselines],
        "baseline_detector_id_hint": BASELINE_DETECTOR_ID,
        "validated": True,
    }


def require_common_information_and_budgets(
    comparison: DetectorFamilyComparison | None,
) -> dict[str, Any]:
    """DGN-012: comparisons MUST share common information and budgets."""
    base = require_baseline_in_comparison(comparison)
    assert comparison is not None
    budget = comparison.budget
    if budget.max_info_tokens <= 0 or budget.max_budget_units <= 0:
        raise BaselineComparisonError(
            "DGN-012 shared budget envelope must be positive",
            reason="invalid_budget",
        )
    if not budget.shared_evidence_ids:
        raise BaselineComparisonError(
            "DGN-012 requires shared evidence ids (common information)",
            reason="missing_shared_evidence",
        )
    for family in comparison.families:
        if family.info_tokens_used > budget.max_info_tokens:
            raise BaselineComparisonError(
                f"DGN-012 family {family.family_id!r} exceeded shared info budget",
                reason="info_budget_exceeded",
            )
        if family.budget_units_used > budget.max_budget_units:
            raise BaselineComparisonError(
                f"DGN-012 family {family.family_id!r} exceeded shared compute budget",
                reason="compute_budget_exceeded",
            )
    return {
        **base,
        "max_info_tokens": budget.max_info_tokens,
        "max_budget_units": budget.max_budget_units,
        "shared_evidence_ids": list(budget.shared_evidence_ids),
        "common_information_and_budgets": True,
    }


def refuse_baseline_omitted_leaderboard(
    *,
    ranked_family_ids: Sequence[str],
    baseline_family_ids: Sequence[str] | None,
) -> None:
    """DGN-012: fail closed when leaderboards omit non-model baselines."""
    if not ranked_family_ids:
        raise BaselineComparisonError(
            "DGN-012 ranked comparison is empty",
            reason="empty_ranking",
        )
    if not baseline_family_ids:
        raise BaselineComparisonError(
            "DGN-012 refuses detector leaderboards without non-model baselines",
            reason="baseline_omitted",
        )
    ranked = {str(x).strip() for x in ranked_family_ids}
    baselines = {str(x).strip() for x in baseline_family_ids if str(x).strip()}
    if not ranked & baselines:
        raise BaselineComparisonError(
            "DGN-012 baselines must appear in the compared ranking set",
            reason="baseline_not_ranked",
        )


def baseline_comparison_payload(
    comparison: DetectorFamilyComparison,
) -> dict[str, Any]:
    """Serialize a validated DGN-012 comparison."""
    return require_common_information_and_budgets(comparison)


def build_baseline_comparison(
    *,
    comparison_id: str,
    budget: SharedComparisonBudget,
    families: Sequence[DetectorFamilyResult] | Mapping[str, Any],
) -> DetectorFamilyComparison:
    """Construct a comparison record; validation is deferred to require_* helpers."""
    if isinstance(families, Mapping):
        raise BaselineComparisonError(
            "DGN-012 families must be a sequence of DetectorFamilyResult",
            reason="invalid_families",
        )
    return DetectorFamilyComparison(
        comparison_id=comparison_id.strip(),
        budget=budget,
        families=tuple(families),
    )
