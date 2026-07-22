"""Counterfactual treatment assignment ordering (RPL-005).

Treatment assignment MUST occur before outcomes are observed. Observing or
recording outcomes prior to a sealed assignment fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

RPL005_REQUIREMENT_ID = "RPL-005"


class AssignmentPhase(str, Enum):
    """Lifecycle phases for counterfactual treatment assignment."""

    UNASSIGNED = "unassigned"
    ASSIGNED = "assigned"
    OUTCOMES_OPEN = "outcomes_open"


class TreatmentArm(str, Enum):
    """Declared treatment arms for a counterfactual pair."""

    CONTROL = "control"
    TREATMENT = "treatment"


class TreatmentAssignmentError(ValueError):
    """Raised when treatment/outcome ordering invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RPL005_REQUIREMENT_ID


@dataclass(frozen=True)
class TreatmentAssignment:
    """Sealed treatment assignment recorded before any outcome observation."""

    assignment_id: str
    trial_id: str
    arm: TreatmentArm
    assigned_before_outcomes: bool = True
    requirement_id: str = RPL005_REQUIREMENT_ID


@dataclass
class TreatmentAssignmentGate:
    """Gate enforcing assignment-before-outcome for a counterfactual unit."""

    unit_id: str
    phase: AssignmentPhase = AssignmentPhase.UNASSIGNED
    assignment: TreatmentAssignment | None = None
    observed_outcomes: list[dict[str, Any]] = field(default_factory=list)
    audit: list[str] = field(default_factory=list)


def assign_treatment(
    gate: TreatmentAssignmentGate,
    *,
    assignment_id: str,
    trial_id: str,
    arm: TreatmentArm | str,
) -> TreatmentAssignment:
    """RPL-005: seal treatment assignment while outcomes are still unobserved."""
    if gate.phase is not AssignmentPhase.UNASSIGNED:
        raise TreatmentAssignmentError(
            "RPL-005 refuses re-assignment after outcomes may have been opened",
            reason="already_assigned",
        )
    if gate.observed_outcomes:
        raise TreatmentAssignmentError(
            "RPL-005 refuses treatment assignment after outcomes were observed",
            reason="outcome_before_assignment",
        )
    if not assignment_id.strip():
        raise TreatmentAssignmentError(
            "assignment_id is required",
            reason="missing_assignment_id",
        )
    if not trial_id.strip():
        raise TreatmentAssignmentError(
            "trial_id is required",
            reason="missing_trial_id",
        )
    arm_value = arm if isinstance(arm, TreatmentArm) else TreatmentArm(str(arm).strip().lower())
    assignment = TreatmentAssignment(
        assignment_id=assignment_id.strip(),
        trial_id=trial_id.strip(),
        arm=arm_value,
        assigned_before_outcomes=True,
    )
    gate.assignment = assignment
    gate.phase = AssignmentPhase.ASSIGNED
    gate.audit.append("rpl005_treatment_assigned")
    return assignment


def open_outcomes(gate: TreatmentAssignmentGate) -> None:
    """Open the outcome window only after a sealed assignment (RPL-005)."""
    if gate.assignment is None or gate.phase is AssignmentPhase.UNASSIGNED:
        raise TreatmentAssignmentError(
            "RPL-005 requires treatment assignment before outcomes are observed",
            reason="outcome_before_assignment",
        )
    gate.phase = AssignmentPhase.OUTCOMES_OPEN
    gate.audit.append("rpl005_outcomes_opened")


def observe_outcome(
    gate: TreatmentAssignmentGate,
    *,
    outcome: Mapping[str, Any],
) -> dict[str, Any]:
    """Record an outcome; fail closed if assignment has not occurred (RPL-005)."""
    if gate.assignment is None or gate.phase is AssignmentPhase.UNASSIGNED:
        raise TreatmentAssignmentError(
            "RPL-005 refuses outcome observation before treatment assignment",
            reason="outcome_before_assignment",
        )
    if gate.phase is AssignmentPhase.ASSIGNED:
        open_outcomes(gate)
    recorded = dict(outcome)
    gate.observed_outcomes.append(recorded)
    gate.audit.append("rpl005_outcome_observed")
    return recorded


def require_assignment_before_outcomes(
    gate: TreatmentAssignmentGate | None,
) -> dict[str, Any]:
    """Assert a sealed assignment exists and no premature outcomes were recorded."""
    if gate is None:
        raise TreatmentAssignmentError(
            "RPL-005 requires a treatment assignment gate for counterfactual paths",
            reason="missing_gate",
        )
    if gate.assignment is None:
        raise TreatmentAssignmentError(
            "RPL-005 requires treatment assignment before outcomes are observed",
            reason="outcome_before_assignment",
        )
    if not gate.assignment.assigned_before_outcomes:
        raise TreatmentAssignmentError(
            "RPL-005 assignment must be sealed before outcomes",
            reason="outcome_before_assignment",
        )
    return {
        "requirement_id": RPL005_REQUIREMENT_ID,
        "unit_id": gate.unit_id,
        "assignment_id": gate.assignment.assignment_id,
        "arm": gate.assignment.arm.value,
        "phase": gate.phase.value,
        "outcome_count": len(gate.observed_outcomes),
        "audit": list(gate.audit),
    }
