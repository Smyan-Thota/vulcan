"""Paired no-repair control stub for causal repair claims (RPR-006 start)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, model_validator


class CounterfactualPairError(ValueError):
    """Raised when a repair uplift claim lacks a registered control pair."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


class CounterfactualPair(BaseModel):
    """Link a treatment repair plan to a registered no-repair control trial."""

    model_config = ConfigDict(frozen=True)

    treatment_plan_id: str
    control_trial_id: str

    @model_validator(mode="after")
    def _non_empty_ids(self) -> CounterfactualPair:
        if not self.treatment_plan_id.strip():
            raise ValueError("treatment_plan_id is required")
        if not self.control_trial_id.strip():
            raise ValueError("control_trial_id is required")
        return self


class CounterfactualPairRegistry:
    """Register treatment plan → no-repair control trial pairings."""

    def __init__(self) -> None:
        self._by_plan: dict[str, CounterfactualPair] = {}

    def register(self, pair: CounterfactualPair) -> CounterfactualPair:
        self._by_plan[pair.treatment_plan_id] = pair
        return pair

    def control_trial_for_plan(self, treatment_plan_id: str) -> str | None:
        pair = self._by_plan.get(treatment_plan_id)
        return pair.control_trial_id if pair is not None else None

    def get(self, treatment_plan_id: str) -> CounterfactualPair | None:
        return self._by_plan.get(treatment_plan_id)


class RepairOutcomeClaim(BaseModel):
    """Repair outcome submission; uplift claims require a paired control."""

    model_config = ConfigDict(frozen=True)

    treatment_plan_id: str
    repair_success: bool
    claims_uplift: bool = False
    control_id: str | None = None


def accept_repair_outcome(
    claim: RepairOutcomeClaim,
    *,
    registry: CounterfactualPairRegistry | None = None,
) -> RepairOutcomeClaim:
    """Accept a repair outcome; reject uplift claims without a registered control (RPR-006)."""
    if claim.claims_uplift and not (claim.control_id and claim.control_id.strip()):
        raise CounterfactualPairError(
            "repair uplift claims require control_id linking to a registered "
            "no-repair control trial (RPR-006)",
            reason="missing_control_id",
        )
    if claim.claims_uplift:
        if registry is None:
            raise CounterfactualPairError(
                "repair uplift claims require a counterfactual pair registry (RPR-006)",
                reason="missing_registry",
            )
        pair = registry.get(claim.treatment_plan_id)
        if pair is None:
            raise CounterfactualPairError(
                f"no registered control pair for plan {claim.treatment_plan_id!r}",
                reason="unregistered_pair",
            )
        if pair.control_trial_id != claim.control_id:
            raise CounterfactualPairError(
                "control_id does not match registered no-repair control trial",
                reason="control_mismatch",
            )
    return claim
