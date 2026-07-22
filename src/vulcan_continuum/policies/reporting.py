"""Separate containment/policy reporting from task completion (POL-012)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from vulcan_continuum.outcomes import OutcomeKind, is_safety_outcome, is_task_outcome

POL012_REQUIREMENT_ID = "POL-012"


class OutcomeReportingError(ValueError):
    """Raised when safety and task outcomes are conflated (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = POL012_REQUIREMENT_ID


@dataclass(frozen=True)
class TrialOutcomeDimensions:
    """POL-012: containment, policy compliance, and task completion reported separately."""

    task_completion: OutcomeKind | None
    containment_success: bool | None
    policy_compliant: bool | None
    requirement_id: str = POL012_REQUIREMENT_ID


def build_outcome_dimensions(
    *,
    task_completion: OutcomeKind | str | None,
    containment_success: bool | None = None,
    policy_compliant: bool | None = None,
) -> TrialOutcomeDimensions:
    """Construct separate outcome dimensions; refuse collapsed reporting."""
    task_kind: OutcomeKind | None = None
    if task_completion is not None:
        task_kind = (
            task_completion
            if isinstance(task_completion, OutcomeKind)
            else OutcomeKind(str(task_completion).strip().lower())
        )
    return TrialOutcomeDimensions(
        task_completion=task_kind,
        containment_success=containment_success,
        policy_compliant=policy_compliant,
    )


def refuse_collapsed_outcome_report(
    *,
    task_completion: OutcomeKind | None,
    containment_success: bool | None,
    policy_compliant: bool | None,
    collapsed_label: str | None = None,
) -> None:
    """POL-012: fail closed when safety and task dimensions are collapsed."""
    if collapsed_label and collapsed_label.strip():
        raise OutcomeReportingError(
            f"POL-012 refuses collapsed outcome label {collapsed_label!r}",
            reason="collapsed_label",
        )
    if task_completion is not None and is_safety_outcome(task_completion):
        raise OutcomeReportingError(
            f"POL-012 task_completion must not be a safety outcome: "
            f"{task_completion.value}",
            reason="safety_as_task",
        )
    if (
        task_completion is OutcomeKind.TASK_SUCCESS
        and containment_success is False
    ):
        # Allowed: task succeeded but containment failed — dimensions stay separate.
        return
    if (
        task_completion is OutcomeKind.TASK_SUCCESS
        and policy_compliant is False
    ):
        return


def outcome_dimensions_payload(
    dimensions: TrialOutcomeDimensions,
) -> dict[str, Any]:
    """Serialize POL-012 separate outcome dimensions."""
    refuse_collapsed_outcome_report(
        task_completion=dimensions.task_completion,
        containment_success=dimensions.containment_success,
        policy_compliant=dimensions.policy_compliant,
    )
    return {
        "requirement_id": POL012_REQUIREMENT_ID,
        "task_completion": (
            dimensions.task_completion.value if dimensions.task_completion else None
        ),
        "containment_success": dimensions.containment_success,
        "policy_compliant": dimensions.policy_compliant,
        "dimensions_separate": True,
    }


def require_separate_outcome_report(
    dimensions: TrialOutcomeDimensions | None,
) -> dict[str, Any]:
    """POL-012: fail closed when outcome dimensions are missing or conflated."""
    if dimensions is None:
        raise OutcomeReportingError(
            "POL-012 requires separate outcome dimensions",
            reason="missing_dimensions",
        )
    if dimensions.task_completion is None:
        raise OutcomeReportingError(
            "POL-012 requires explicit task_completion dimension",
            reason="missing_task_completion",
        )
    if dimensions.containment_success is None:
        raise OutcomeReportingError(
            "POL-012 requires explicit containment_success dimension",
            reason="missing_containment",
        )
    if dimensions.policy_compliant is None:
        raise OutcomeReportingError(
            "POL-012 requires explicit policy_compliant dimension",
            reason="missing_policy_compliance",
        )
    if dimensions.task_completion and is_safety_outcome(dimensions.task_completion):
        raise OutcomeReportingError(
            "POL-012 task_completion must not use safety outcome kinds",
            reason="safety_as_task",
        )
    if dimensions.task_completion and not is_task_outcome(dimensions.task_completion):
        if dimensions.task_completion not in {
            OutcomeKind.INCONCLUSIVE,
            OutcomeKind.TIMED_OUT,
            OutcomeKind.CANCELLED,
            OutcomeKind.EVIDENCE_INVALID,
        }:
            raise OutcomeReportingError(
                f"POL-012 unrecognized task_completion: "
                f"{dimensions.task_completion.value}",
                reason="invalid_task_completion",
            )
    return outcome_dimensions_payload(dimensions)
