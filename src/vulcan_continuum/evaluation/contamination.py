"""Contamination probes, canaries, freshness, and retirement (EVL-014)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

EVL014_REQUIREMENT_ID = "EVL-014"


class ContaminationOpsError(ValueError):
    """Raised when contamination controls are not operational (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL014_REQUIREMENT_ID


@dataclass(frozen=True)
class ContaminationOpsPlan:
    """Operational contamination and task-health controls."""

    probes_operational: bool
    canaries_operational: bool
    freshness_rules_operational: bool
    retirement_rules_operational: bool
    last_probe_at: datetime | None = None
    requirement_id: str = EVL014_REQUIREMENT_ID


def require_operational_contamination_controls(
    plan: ContaminationOpsPlan | None,
) -> dict[str, Any]:
    """EVL-014: contamination probes, canaries, freshness, retirement operational."""
    if plan is None:
        raise ContaminationOpsError(
            "EVL-014 requires an operational contamination controls plan",
            reason="missing_plan",
        )
    missing: list[str] = []
    if not plan.probes_operational:
        missing.append("probes")
    if not plan.canaries_operational:
        missing.append("canaries")
    if not plan.freshness_rules_operational:
        missing.append("freshness_rules")
    if not plan.retirement_rules_operational:
        missing.append("retirement_rules")
    if missing:
        raise ContaminationOpsError(
            "EVL-014 non-operational contamination controls: "
            + ", ".join(missing),
            reason="non_operational_controls",
        )
    if plan.last_probe_at is not None and plan.last_probe_at.tzinfo is None:
        raise ContaminationOpsError(
            "EVL-014 last_probe_at must be timezone-aware when provided",
            reason="invalid_probe_timestamp",
        )
    return {
        "requirement_id": EVL014_REQUIREMENT_ID,
        "probes_operational": True,
        "canaries_operational": True,
        "freshness_rules_operational": True,
        "retirement_rules_operational": True,
        "operational": True,
    }


def refuse_stale_task_without_retirement(
    *,
    task_retired: bool,
    freshness_violated: bool,
) -> None:
    """EVL-014: stale tasks MUST trigger retirement rules."""
    if freshness_violated and not task_retired:
        raise ContaminationOpsError(
            "EVL-014 refuses stale tasks without retirement",
            reason="freshness_violation",
        )
