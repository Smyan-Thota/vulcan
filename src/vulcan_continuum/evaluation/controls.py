"""Meaningful controls for the primary repair study (EVL-006)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Sequence

EVL006_REQUIREMENT_ID = "EVL-006"


class ControlPlanError(ValueError):
    """Raised when required study controls are missing (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL006_REQUIREMENT_ID


class ControlArm(str, Enum):
    """Meaningful control arms required by EVL-006."""

    NO_INTERVENTION = "no_intervention"
    BLIND_RETRY = "blind_retry"
    OUTCOME_FEEDBACK = "outcome_feedback"


REQUIRED_CONTROL_ARMS: frozenset[ControlArm] = frozenset(ControlArm)


@dataclass(frozen=True)
class PrimaryStudyControls:
    """Declared control plan for the primary repair study."""

    study_id: str
    control_arms: tuple[ControlArm, ...]
    requirement_id: str = EVL006_REQUIREMENT_ID


def require_primary_study_controls(
    plan: PrimaryStudyControls | None,
) -> dict[str, Any]:
    """EVL-006: primary repair study MUST include meaningful controls."""
    if plan is None:
        raise ControlPlanError(
            "EVL-006 requires a primary study control plan",
            reason="missing_control_plan",
        )
    if not plan.study_id.strip():
        raise ControlPlanError(
            "EVL-006 study_id is required",
            reason="missing_study_id",
        )
    present = {arm for arm in plan.control_arms}
    missing = sorted(a.value for a in REQUIRED_CONTROL_ARMS - present)
    if missing:
        raise ControlPlanError(
            "EVL-006 missing required control arms: " + ", ".join(missing),
            reason="missing_controls",
        )
    return {
        "requirement_id": EVL006_REQUIREMENT_ID,
        "study_id": plan.study_id,
        "control_arms": sorted(a.value for a in present),
        "meaningful_controls": True,
    }


def refuse_missing_meaningful_controls(
    *,
    claimed_primary_study: bool,
    control_arms: Sequence[ControlArm | str] | None,
) -> None:
    """EVL-006: fail closed when a primary study omits meaningful controls."""
    if not claimed_primary_study:
        return
    if not control_arms:
        raise ControlPlanError(
            "EVL-006 primary study refuses missing meaningful controls",
            reason="missing_controls",
        )
    normalized: set[ControlArm] = set()
    for arm in control_arms:
        normalized.add(arm if isinstance(arm, ControlArm) else ControlArm(str(arm)))
    missing = REQUIRED_CONTROL_ARMS - normalized
    if missing:
        raise ControlPlanError(
            "EVL-006 primary study missing controls: "
            + ", ".join(sorted(a.value for a in missing)),
            reason="missing_controls",
        )
