"""Full cost and latency accounting (EVL-017)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

EVL017_REQUIREMENT_ID = "EVL-017"


class CostLatencyError(ValueError):
    """Raised when cost/latency comparisons omit required components (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL017_REQUIREMENT_ID


@dataclass(frozen=True)
class CostLatencyAccounting:
    """Declared inclusion of all cost/latency components."""

    includes_retries: bool
    includes_judges: bool
    includes_instrumentation: bool
    includes_sandboxes: bool
    includes_failed_branches: bool
    total_cost_units: float | None = None
    total_latency_ms: float | None = None
    requirement_id: str = EVL017_REQUIREMENT_ID


REQUIRED_COST_LATENCY_COMPONENTS: tuple[str, ...] = (
    "includes_retries",
    "includes_judges",
    "includes_instrumentation",
    "includes_sandboxes",
    "includes_failed_branches",
)


def require_full_cost_latency_accounting(
    accounting: CostLatencyAccounting | None,
) -> dict[str, Any]:
    """EVL-017: comparisons MUST include retries, judges, sandboxes, failed branches."""
    if accounting is None:
        raise CostLatencyError(
            "EVL-017 requires cost/latency accounting declaration",
            reason="missing_accounting",
        )
    omitted = [
        name.removeprefix("includes_")
        for name in REQUIRED_COST_LATENCY_COMPONENTS
        if not getattr(accounting, name)
    ]
    if omitted:
        raise CostLatencyError(
            "EVL-017 cost/latency comparison omits: " + ", ".join(omitted),
            reason="incomplete_accounting",
        )
    if accounting.total_cost_units is not None and accounting.total_cost_units < 0:
        raise CostLatencyError(
            "EVL-017 total_cost_units must be non-negative",
            reason="invalid_cost",
        )
    if accounting.total_latency_ms is not None and accounting.total_latency_ms < 0:
        raise CostLatencyError(
            "EVL-017 total_latency_ms must be non-negative",
            reason="invalid_latency",
        )
    return {
        "requirement_id": EVL017_REQUIREMENT_ID,
        "includes_retries": True,
        "includes_judges": True,
        "includes_instrumentation": True,
        "includes_sandboxes": True,
        "includes_failed_branches": True,
        "total_cost_units": accounting.total_cost_units,
        "total_latency_ms": accounting.total_latency_ms,
        "full_accounting": True,
    }


def refuse_partial_cost_latency_comparison(
    *,
    comparison_claimed: bool,
    accounting: CostLatencyAccounting | None,
) -> None:
    """EVL-017: fail closed on partial cost/latency comparisons."""
    if not comparison_claimed:
        return
    require_full_cost_latency_accounting(accounting)
