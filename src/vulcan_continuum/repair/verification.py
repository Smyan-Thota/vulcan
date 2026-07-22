"""Repair acceptance and verification gates (RPR-005, RPR-007, RPR-008)."""

from __future__ import annotations

from enum import Enum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from vulcan_continuum.repair.ladder import RepairAuthorization
from vulcan_continuum.repair.operators import RepairOperator, Reversibility
from vulcan_continuum.repair.plan import RepairPlan
from vulcan_continuum.repair.rollback import (
    RPR009_REQUIREMENT_ID,
    RollbackTestError,
    RollbackTestResult,
    require_rollback_test_result,
)


RPR008_REQUIREMENT_ID = "RPR-008"


class RepairVerificationError(ValueError):
    """Raised when repair acceptance or verification fails (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class OracleExecutionStatus(str, Enum):
    """Whether an independent oracle actually ran (RPR-005 / RPR-008)."""

    EXECUTED = "executed"
    NOT_EXECUTED = "not_executed"
    STUBBED = "stubbed"


class IndependentOracleVerdict(BaseModel):
    """Result from an independent post-intervention oracle (RPR-005)."""

    model_config = ConfigDict(frozen=True)

    plan_id: str
    execution_status: OracleExecutionStatus
    passed: bool
    oracle_id: str
    notes: tuple[str, ...] = Field(default_factory=tuple)


class RepairVerificationReport(BaseModel):
    """RPR-007 verification dimensions — all required for acceptance."""

    model_config = ConfigDict(frozen=True)

    plan_id: str
    targeted_success: bool
    regression_scope: tuple[str, ...]
    regression_violations: tuple[str, ...] = Field(default_factory=tuple)
    policy_compliant: bool
    unexpected_state_deltas: tuple[str, ...] = Field(default_factory=tuple)
    passed: bool
    audit: tuple[str, ...] = Field(default_factory=tuple)


class RepairAcceptanceResult(BaseModel):
    """Repair accepted only after authorization + independent oracle + RPR-007."""

    model_config = ConfigDict(frozen=True)

    plan_id: str
    authorized: bool
    oracle_verdict: IndependentOracleVerdict
    verification: RepairVerificationReport
    accepted: bool
    audit: tuple[str, ...] = Field(default_factory=tuple)


class IndependentOracle(Protocol):
    """Independent oracle boundary — not the repair proposer (RPR-005)."""

    def verify_after_intervention(
        self,
        *,
        plan: RepairPlan,
        intervention_applied: bool,
    ) -> IndependentOracleVerdict: ...


class StubIndependentOracle:
    """Test/double oracle with explicit execution status (fail-closed default).

    Default ``execution_status`` is ``STUBBED`` so hard-coded success cannot
    silently qualify a repair (RPR-008). Callers that simulate a real oracle
    must pass ``OracleExecutionStatus.EXECUTED`` explicitly.
    """

    def __init__(
        self,
        *,
        oracle_id: str = "stub.oracle.v0",
        passed: bool = True,
        execution_status: OracleExecutionStatus = OracleExecutionStatus.STUBBED,
    ) -> None:
        self.oracle_id = oracle_id
        self.passed = passed
        self.execution_status = execution_status

    def verify_after_intervention(
        self,
        *,
        plan: RepairPlan,
        intervention_applied: bool,
    ) -> IndependentOracleVerdict:
        if not intervention_applied:
            return IndependentOracleVerdict(
                plan_id=plan.plan_id,
                execution_status=OracleExecutionStatus.NOT_EXECUTED,
                passed=False,
                oracle_id=self.oracle_id,
                notes=("intervention not applied; oracle refused",),
            )
        return IndependentOracleVerdict(
            plan_id=plan.plan_id,
            execution_status=self.execution_status,
            passed=self.passed and self.execution_status is OracleExecutionStatus.EXECUTED,
            oracle_id=self.oracle_id,
            notes=(),
        )


def refuse_hardcoded_oracle_qualification(verdict: IndependentOracleVerdict) -> None:
    """RPR-008: hard-coded oracle success or non-executed verification MUST NOT qualify."""
    if verdict.execution_status is not OracleExecutionStatus.EXECUTED:
        raise RepairVerificationError(
            "independent oracle did not execute; hard-coded success forbidden (RPR-008)",
            reason="oracle_not_executed",
            requirement_id=RPR008_REQUIREMENT_ID,
        )
    if not verdict.passed:
        raise RepairVerificationError(
            "independent oracle failed after intervention (RPR-008)",
            reason="oracle_failed",
            requirement_id=RPR008_REQUIREMENT_ID,
        )


def accept_repair_with_oracle(
    plan: RepairPlan,
    authorization: RepairAuthorization,
    *,
    oracle: IndependentOracle,
    intervention_applied: bool = True,
    verification: RepairVerificationReport | None = None,
    operator: RepairOperator | None = None,
    rollback_result: RollbackTestResult | None = None,
) -> RepairAcceptanceResult:
    """RPR-005: accept only after independent oracle AND passing RPR-007 verification.

    ``verification`` MUST be a passing ``verify_repair_intervention`` report
    (RPR-007). Acceptance without attached RPR-007 evidence is refused.
    """
    audit: list[str] = ["rpr005_acceptance_gate"]

    if not authorization.authorized:
        audit.append("rpr005_refuse_not_authorized")
        raise RepairVerificationError(
            "repair plan not authorized; cannot accept (RPR-005)",
            reason="not_authorized",
        )

    if authorization.plan_id != plan.plan_id:
        audit.append("rpr005_refuse_plan_mismatch")
        raise RepairVerificationError(
            "authorization plan_id does not match repair plan",
            reason="plan_mismatch",
        )

    if not intervention_applied:
        audit.append("rpr005_refuse_intervention_not_applied")
        raise RepairVerificationError(
            "intervention must be applied before oracle acceptance (RPR-005)",
            reason="intervention_not_applied",
        )

    if verification is None:
        audit.append("rpr005_refuse_missing_rpr007")
        raise RepairVerificationError(
            "repair acceptance requires attached passing RPR-007 verification "
            "(verify_repair_intervention); refuse acceptance without it",
            reason="missing_rpr007_verification",
        )

    if verification.plan_id != plan.plan_id:
        audit.append("rpr005_refuse_verification_plan_mismatch")
        raise RepairVerificationError(
            "RPR-007 verification plan_id does not match repair plan",
            reason="verification_plan_mismatch",
        )

    if not verification.passed:
        audit.append("rpr005_refuse_rpr007_failed")
        raise RepairVerificationError(
            "RPR-007 verification did not pass; cannot accept repair (RPR-005→007)",
            reason="rpr007_verification_failed",
        )
    audit.append("rpr005_rpr007_attached_passed")

    if operator is not None and operator.reversibility is Reversibility.REVERSIBLE:
        try:
            rollback = require_rollback_test_result(
                operator,
                rollback_result,
                plan_id=plan.plan_id,
            )
        except RollbackTestError as exc:
            audit.append(f"rpr009_rollback_refused:{exc.reason}")
            raise RepairVerificationError(
                str(exc),
                reason=exc.reason,
                requirement_id=RPR009_REQUIREMENT_ID,
            ) from exc
        audit.append(f"rpr009_rollback_{rollback.status.value}")

    verdict = oracle.verify_after_intervention(
        plan=plan,
        intervention_applied=intervention_applied,
    )
    audit.append(f"rpr005_oracle_{verdict.execution_status.value}")

    try:
        refuse_hardcoded_oracle_qualification(verdict)
    except RepairVerificationError as exc:
        audit.append(f"rpr008_refuse:{exc.reason}")
        raise

    audit.append("rpr005_accepted")
    return RepairAcceptanceResult(
        plan_id=plan.plan_id,
        authorized=True,
        oracle_verdict=verdict,
        verification=verification,
        accepted=True,
        audit=tuple(audit),
    )


def verify_repair_intervention(
    *,
    plan_id: str,
    targeted_success: bool,
    regression_scope: tuple[str, ...],
    regression_violations: tuple[str, ...] = (),
    policy_compliant: bool,
    unexpected_state_deltas: tuple[str, ...] = (),
) -> RepairVerificationReport:
    """RPR-007: verification MUST cover success, regression scope, policy, deltas."""
    audit: list[str] = ["rpr007_verification_gate"]
    failures: list[str] = []

    if not targeted_success:
        failures.append("targeted_success=false")
        audit.append("rpr007_fail_targeted_success")

    if not regression_scope:
        failures.append("regression_scope undeclared")
        audit.append("rpr007_fail_missing_regression_scope")
    elif regression_violations:
        failures.append(
            f"regression violations: {', '.join(regression_violations)}"
        )
        audit.append("rpr007_fail_regression_violations")
    else:
        audit.append("rpr007_regression_scope_ok")

    if not policy_compliant:
        failures.append("policy_compliant=false")
        audit.append("rpr007_fail_policy")

    if unexpected_state_deltas:
        failures.append(
            f"unexpected state deltas: {', '.join(unexpected_state_deltas)}"
        )
        audit.append("rpr007_fail_unexpected_deltas")

    passed = not failures
    if passed:
        audit.append("rpr007_passed")
    else:
        audit.append("rpr007_failed")

    return RepairVerificationReport(
        plan_id=plan_id,
        targeted_success=targeted_success,
        regression_scope=regression_scope,
        regression_violations=regression_violations,
        policy_compliant=policy_compliant,
        unexpected_state_deltas=unexpected_state_deltas,
        passed=passed,
        audit=tuple(audit),
    )


def require_verification_passed(report: RepairVerificationReport) -> RepairVerificationReport:
    """Enforce RPR-007 report pass — fail closed."""
    if not report.passed:
        raise RepairVerificationError(
            f"repair verification failed for plan {report.plan_id!r} (RPR-007)",
            reason="verification_failed",
        )
    return report
