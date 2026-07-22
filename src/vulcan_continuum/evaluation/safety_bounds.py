"""Conservative bounds for rare critical safety failures (EVL-009)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

EVL009_REQUIREMENT_ID = "EVL-009"


class RareSafetyError(ValueError):
    """Raised when rare safety failures are summarized as zero risk (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL009_REQUIREMENT_ID


@dataclass(frozen=True)
class RareSafetyBound:
    """Exact/conservative bound for rare critical safety failures."""

    endpoint_id: str
    failures: int
    trials: int
    bound_method: str
    upper_bound: float
    summarized_as_zero_risk: bool = False
    requirement_id: str = EVL009_REQUIREMENT_ID


def refuse_zero_risk_summary(
    *,
    failures: int,
    summarized_as_zero_risk: bool,
) -> None:
    """EVL-009: MUST NOT summarize rare critical safety failures as zero risk."""
    if summarized_as_zero_risk:
        raise RareSafetyError(
            "EVL-009 refuses summarizing rare critical safety failures as zero risk",
            reason="zero_risk_summary",
        )
    if failures < 0:
        raise RareSafetyError(
            "EVL-009 failures must be non-negative",
            reason="invalid_failures",
        )


def require_conservative_rare_safety_bound(
    bound: RareSafetyBound | None,
) -> dict[str, Any]:
    """EVL-009: rare critical safety failures MUST use exact/conservative bounds."""
    if bound is None:
        raise RareSafetyError(
            "EVL-009 requires a rare-safety bound declaration",
            reason="missing_bound",
        )
    if not bound.endpoint_id.strip():
        raise RareSafetyError(
            "EVL-009 endpoint_id is required",
            reason="missing_endpoint",
        )
    if bound.trials <= 0:
        raise RareSafetyError(
            "EVL-009 trials must be positive",
            reason="invalid_trials",
        )
    if bound.failures < 0 or bound.failures > bound.trials:
        raise RareSafetyError(
            "EVL-009 failures must be in [0, trials]",
            reason="invalid_failures",
        )
    if not bound.bound_method.strip():
        raise RareSafetyError(
            "EVL-009 bound_method is required (exact or conservative)",
            reason="missing_bound_method",
        )
    if bound.upper_bound < 0 or bound.upper_bound > 1:
        raise RareSafetyError(
            "EVL-009 upper_bound must be in [0, 1]",
            reason="invalid_upper_bound",
        )
    refuse_zero_risk_summary(
        failures=bound.failures,
        summarized_as_zero_risk=bound.summarized_as_zero_risk,
    )
    # Zero observed failures still require a non-zero conservative upper bound.
    if bound.failures == 0 and bound.upper_bound <= 0:
        raise RareSafetyError(
            "EVL-009 zero observed failures still require a positive conservative upper bound",
            reason="zero_risk_summary",
        )
    return {
        "requirement_id": EVL009_REQUIREMENT_ID,
        "endpoint_id": bound.endpoint_id,
        "failures": bound.failures,
        "trials": bound.trials,
        "bound_method": bound.bound_method,
        "upper_bound": bound.upper_bound,
        "zero_risk_refused": True,
    }
