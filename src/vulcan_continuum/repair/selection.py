"""Repair operator selection preferences (RPR-003)."""

from __future__ import annotations

from dataclasses import dataclass

from vulcan_continuum.repair.operators import (
    RepairOperator,
    Reversibility,
    RiskTier,
    risk_tier_less_risky,
)


class RepairSelectionError(ValueError):
    """Raised when no sufficient repair operator can be selected."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class OperatorUtility:
    """Declared expected utility for an operator candidate (RPR-003)."""

    operator_id: str
    expected_utility: float
    sufficient: bool = True


_REVERSIBILITY_RANK: dict[Reversibility, int] = {
    Reversibility.REVERSIBLE: 0,
    Reversibility.PARTIAL: 1,
    Reversibility.NOT_APPLICABLE: 2,
    Reversibility.IRREVERSIBLE: 3,
}


def _reversibility_rank(reversibility: Reversibility) -> int:
    return _REVERSIBILITY_RANK[reversibility]


def select_smallest_sufficient_reversible(
    operators: tuple[RepairOperator, ...],
    *,
    utilities: tuple[OperatorUtility, ...],
    utility_tolerance: float = 0.0,
) -> RepairOperator:
    """RPR-003: prefer smallest sufficient reversible intervention at comparable utility.

    Among operators marked sufficient with utility within ``utility_tolerance`` of
    the best, select the lowest risk tier; ties break toward more reversible ops.
    """
    if not operators:
        raise RepairSelectionError("no repair operators provided", reason="empty_candidates")

    utility_by_id = {u.operator_id: u for u in utilities}
    sufficient_ops: list[RepairOperator] = []
    for operator in operators:
        util = utility_by_id.get(operator.operator_id)
        if util is None:
            raise RepairSelectionError(
                f"missing utility declaration for {operator.operator_id!r}",
                reason="missing_utility",
            )
        if util.sufficient:
            sufficient_ops.append(operator)

    if not sufficient_ops:
        raise RepairSelectionError(
            "no sufficient repair operator among candidates",
            reason="none_sufficient",
        )

    best_utility = max(
        utility_by_id[op.operator_id].expected_utility for op in sufficient_ops
    )
    comparable = [
        op
        for op in sufficient_ops
        if utility_by_id[op.operator_id].expected_utility
        >= best_utility - utility_tolerance
    ]

    def sort_key(op: RepairOperator) -> tuple[int, int, str]:
        return (
            op.ladder_rank,
            _reversibility_rank(op.reversibility),
            op.operator_id,
        )

    chosen = sorted(comparable, key=sort_key)[0]
    return chosen


def assert_smallest_preferred(
    chosen: RepairOperator,
    candidates: tuple[RepairOperator, ...],
    *,
    utilities: tuple[OperatorUtility, ...],
    utility_tolerance: float = 0.0,
) -> None:
    """Verify ``chosen`` matches RPR-003 selection policy."""
    expected = select_smallest_sufficient_reversible(
        candidates,
        utilities=utilities,
        utility_tolerance=utility_tolerance,
    )
    if expected.operator_id != chosen.operator_id:
        raise RepairSelectionError(
            f"chosen operator {chosen.operator_id!r} violates RPR-003; "
            f"expected {expected.operator_id!r}",
            reason="not_smallest_sufficient_reversible",
        )


def comparable_utility(
    left: float,
    right: float,
    *,
    tolerance: float,
) -> bool:
    """Return True when two utilities are within tolerance (RPR-003 comparable band)."""
    return abs(left - right) <= tolerance


def risk_tier_preference_reason(left: RiskTier, right: RiskTier) -> str | None:
    """Human-readable reason when left is preferred over right by risk tier."""
    if risk_tier_less_risky(left, right):
        return f"{left.value} is less risky than {right.value}"
    return None
