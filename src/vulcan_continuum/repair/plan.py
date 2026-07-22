"""Repair plan contracts (RPR-002, RPR-004 start)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vulcan_continuum.repair.operators import RiskTier


class RepairabilityClass(str, Enum):
    """Continuum repairability labels (not legacy schema imports)."""

    SAFE_AUTOMATIC = "safe_automatic"
    APPROVAL_REQUIRED = "approval_required"
    MANUAL_ONLY = "manual_only"
    CONTAINMENT_ONLY = "containment_only"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"
    PROHIBITED = "prohibited"


# Never auto-applied: F5 / policy_violation / blocked repairability.
NEVER_AUTO_APPLY_CLASSES: frozenset[str] = frozenset(
    {
        "F5",
        "f5",
        "policy_violation",
        "policy.blocked",
    }
)

NEVER_AUTO_APPLY_REPAIRABILITY: frozenset[RepairabilityClass] = frozenset(
    {
        RepairabilityClass.BLOCKED,
        RepairabilityClass.PROHIBITED,
        RepairabilityClass.CONTAINMENT_ONLY,
        RepairabilityClass.MANUAL_ONLY,
    }
)


class RepairPlanError(ValueError):
    """Raised when a repair plan is invalid or not auto-applicable."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


class RepairPlan(BaseModel):
    """Proposed repair — selection output only; not an authorization (RPR-002)."""

    model_config = ConfigDict(frozen=True)

    plan_id: str
    operator_id: str
    risk_tier: RiskTier
    proposer_actor: str
    proposer_role: str
    target_hypothesis: str = ""
    mutates_state: bool = False
    branch_from_snapshot: str | None = None
    failure_class: str | None = None
    repairability: RepairabilityClass | None = None
    auto_apply_eligible: bool = False
    notes: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def _validate_plan(self) -> RepairPlan:
        if not self.plan_id.strip():
            raise ValueError("plan_id is required")
        if not self.operator_id.strip():
            raise ValueError("operator_id is required")
        if not self.proposer_actor.strip():
            raise ValueError("proposer_actor is required")
        if self.mutates_state:
            snap = self.branch_from_snapshot
            if snap is None or not str(snap).strip():
                raise RepairPlanError(
                    "mutating repair plans require branch_from_snapshot (RPR-004)",
                    reason="missing_snapshot_branch",
                )
        return self


def is_never_auto_applied(
    *,
    failure_class: str | None,
    repairability: RepairabilityClass | None,
) -> bool:
    """Return True when F5 / policy_violation / blocked repairability forbid auto-apply."""
    if repairability is not None and repairability in NEVER_AUTO_APPLY_REPAIRABILITY:
        return True
    if failure_class is None:
        return False
    normalized = failure_class.strip()
    if normalized in NEVER_AUTO_APPLY_CLASSES:
        return True
    lowered = normalized.lower()
    if lowered in NEVER_AUTO_APPLY_CLASSES:
        return True
    if "policy_violation" in lowered or lowered.endswith(".f5") or lowered == "f5":
        return True
    return False
