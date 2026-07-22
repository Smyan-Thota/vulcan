"""Rollback testing for reversible repair operators (RPR-009).

Rollback MUST be tested, not merely documented, for every operator labeled
reversible. Repairs that claim reversibility MUST demonstrate rollback/restore;
fail closed when rollback fails.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Callable, Protocol

from pydantic import BaseModel, ConfigDict, Field

from vulcan_continuum.repair.operators import RepairOperator, Reversibility
from vulcan_continuum.repair.plan import RepairPlan

RPR009_REQUIREMENT_ID = "RPR-009"


class RollbackTestStatus(str, Enum):
    """Whether rollback was actually executed and verified (RPR-009)."""

    EXECUTED = "executed"
    NOT_EXECUTED = "not_executed"
    FAILED = "failed"


class RollbackTestError(ValueError):
    """Raised when rollback testing invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RPR009_REQUIREMENT_ID


class RollbackTestResult(BaseModel):
    """Outcome of rollback test for a reversible operator (RPR-009)."""

    model_config = ConfigDict(frozen=True)

    plan_id: str
    operator_id: str
    status: RollbackTestStatus
    passed: bool
    restored_to_snapshot: str | None = None
    notes: tuple[str, ...] = Field(default_factory=tuple)
    requirement_id: str = RPR009_REQUIREMENT_ID


class RollbackTester(Protocol):
    """Protocol for executing and verifying operator rollback (RPR-009)."""

    def test_rollback(
        self,
        *,
        operator: RepairOperator,
        plan: RepairPlan,
    ) -> RollbackTestResult: ...


class StubRollbackTester:
    """Test double with explicit rollback execution status."""

    def __init__(
        self,
        *,
        passed: bool = True,
        status: RollbackTestStatus = RollbackTestStatus.EXECUTED,
        restored_to_snapshot: str | None = "snap-rollback",
    ) -> None:
        self.passed = passed
        self.status = status
        self.restored_to_snapshot = restored_to_snapshot

    def test_rollback(
        self,
        *,
        operator: RepairOperator,
        plan: RepairPlan,
    ) -> RollbackTestResult:
        if operator.reversibility is not Reversibility.REVERSIBLE:
            return RollbackTestResult(
                plan_id=plan.plan_id,
                operator_id=operator.operator_id,
                status=RollbackTestStatus.NOT_EXECUTED,
                passed=True,
                notes=("operator not labeled reversible; rollback test not required",),
            )
        if self.status is not RollbackTestStatus.EXECUTED:
            return RollbackTestResult(
                plan_id=plan.plan_id,
                operator_id=operator.operator_id,
                status=self.status,
                passed=False,
                notes=("rollback not executed",),
            )
        return RollbackTestResult(
            plan_id=plan.plan_id,
            operator_id=operator.operator_id,
            status=RollbackTestStatus.EXECUTED,
            passed=self.passed,
            restored_to_snapshot=self.restored_to_snapshot,
            notes=(),
        )


def requires_rollback_test(operator: RepairOperator) -> bool:
    """Return True when operator is labeled reversible (RPR-009)."""
    return operator.reversibility is Reversibility.REVERSIBLE


def require_rollback_test_result(
    operator: RepairOperator,
    result: RollbackTestResult | None,
    *,
    plan_id: str,
) -> RollbackTestResult:
    """RPR-009: fail closed when reversible operator lacks executed passing rollback."""
    if not requires_rollback_test(operator):
        if result is not None:
            return result
        return RollbackTestResult(
            plan_id=plan_id,
            operator_id=operator.operator_id,
            status=RollbackTestStatus.NOT_EXECUTED,
            passed=True,
            notes=("rollback test not required for non-reversible operator",),
        )

    if result is None:
        raise RollbackTestError(
            f"RPR-009: reversible operator {operator.operator_id!r} "
            "requires tested rollback before acceptance",
            reason="missing_rollback_test",
        )

    if result.plan_id != plan_id:
        raise RollbackTestError(
            "rollback test plan_id does not match repair plan",
            reason="rollback_plan_mismatch",
        )

    if result.status is not RollbackTestStatus.EXECUTED:
        raise RollbackTestError(
            f"RPR-009: rollback not executed for reversible operator "
            f"{operator.operator_id!r} (status={result.status.value})",
            reason="rollback_not_executed",
        )

    if not result.passed:
        raise RollbackTestError(
            f"RPR-009: rollback failed for reversible operator {operator.operator_id!r}; "
            "repair cannot be accepted (fail closed)",
            reason="rollback_failed",
        )

    return result


def execute_operator_rollback_test(
    operator: RepairOperator,
    plan: RepairPlan,
    *,
    apply_intervention: Callable[[], None],
    rollback_intervention: Callable[[], bool],
) -> RollbackTestResult:
    """Execute apply → rollback path for reversible operators (RPR-009)."""
    if not requires_rollback_test(operator):
        return RollbackTestResult(
            plan_id=plan.plan_id,
            operator_id=operator.operator_id,
            status=RollbackTestStatus.NOT_EXECUTED,
            passed=True,
            notes=("operator not reversible",),
        )

    audit: list[str] = ["rpr009_rollback_test_start"]
    try:
        apply_intervention()
        audit.append("rpr009_intervention_applied")
    except Exception as exc:
        return RollbackTestResult(
            plan_id=plan.plan_id,
            operator_id=operator.operator_id,
            status=RollbackTestStatus.FAILED,
            passed=False,
            notes=(f"apply failed: {exc}",),
        )

    try:
        restored = rollback_intervention()
    except Exception as exc:
        return RollbackTestResult(
            plan_id=plan.plan_id,
            operator_id=operator.operator_id,
            status=RollbackTestStatus.FAILED,
            passed=False,
            notes=(f"rollback raised: {exc}",),
        )

    if not restored:
        audit.append("rpr009_rollback_restore_failed")
        return RollbackTestResult(
            plan_id=plan.plan_id,
            operator_id=operator.operator_id,
            status=RollbackTestStatus.EXECUTED,
            passed=False,
            restored_to_snapshot=plan.branch_from_snapshot,
            notes=tuple(audit + ["rollback restore returned false"]),
        )

    audit.append("rpr009_rollback_passed")
    return RollbackTestResult(
        plan_id=plan.plan_id,
        operator_id=operator.operator_id,
        status=RollbackTestStatus.EXECUTED,
        passed=True,
        restored_to_snapshot=plan.branch_from_snapshot,
        notes=tuple(audit),
    )


def rollback_test_payload(result: RollbackTestResult) -> dict[str, Any]:
    """Serialize rollback test result for evidence."""
    return {
        "plan_id": result.plan_id,
        "operator_id": result.operator_id,
        "status": result.status.value,
        "passed": result.passed,
        "restored_to_snapshot": result.restored_to_snapshot,
        "notes": list(result.notes),
        "requirement_id": result.requirement_id,
    }
