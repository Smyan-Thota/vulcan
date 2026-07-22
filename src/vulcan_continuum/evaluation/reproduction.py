"""Independent reproduction of representative core claims (EVL-015)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

EVL015_REQUIREMENT_ID = "EVL-015"


class ReproductionError(ValueError):
    """Raised when independent reproduction requirements fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL015_REQUIREMENT_ID


@dataclass(frozen=True)
class ReproductionPlan:
    """Plan for independent reproduction of core claims."""

    core_claim_ids: tuple[str, ...]
    independently_reproduced: tuple[str, ...]
    minimum_fraction: float = 0.1
    requirement_id: str = EVL015_REQUIREMENT_ID


def require_independent_reproduction_subset(
    plan: ReproductionPlan | None,
) -> dict[str, Any]:
    """EVL-015: a representative subset of core claims MUST be reproduced."""
    if plan is None:
        raise ReproductionError(
            "EVL-015 requires a reproduction plan",
            reason="missing_plan",
        )
    if not plan.core_claim_ids:
        raise ReproductionError(
            "EVL-015 core_claim_ids must be non-empty",
            reason="missing_core_claims",
        )
    if not 0 < plan.minimum_fraction <= 1:
        raise ReproductionError(
            "EVL-015 minimum_fraction must be in (0, 1]",
            reason="invalid_minimum_fraction",
        )
    core = {c.strip() for c in plan.core_claim_ids if c.strip()}
    reproduced = {c.strip() for c in plan.independently_reproduced if c.strip()}
    if not reproduced:
        raise ReproductionError(
            "EVL-015 independently_reproduced must be non-empty",
            reason="missing_reproductions",
        )
    unknown = reproduced - core
    if unknown:
        raise ReproductionError(
            "EVL-015 reproductions outside core claims: "
            + ", ".join(sorted(unknown)),
            reason="non_core_reproduction",
        )
    fraction = len(reproduced) / len(core)
    if fraction < plan.minimum_fraction:
        raise ReproductionError(
            "EVL-015 reproduced fraction below minimum "
            f"({fraction:.3f} < {plan.minimum_fraction})",
            reason="insufficient_reproduction",
        )
    return {
        "requirement_id": EVL015_REQUIREMENT_ID,
        "core_claim_count": len(core),
        "reproduced_count": len(reproduced),
        "reproduced_fraction": fraction,
        "independently_reproduced": True,
    }


def refuse_unreproduced_core_claim_display(
    *,
    claim_id: str,
    core_claim_ids: Sequence[str],
    independently_reproduced: Sequence[str],
) -> None:
    """EVL-015: fail closed when displaying unreproduced core claims as verified."""
    core = frozenset(core_claim_ids)
    if claim_id not in core:
        return
    if claim_id not in independently_reproduced:
        raise ReproductionError(
            f"EVL-015 refuses displaying unreproduced core claim {claim_id!r}",
            reason="unreproduced_core_claim",
        )
