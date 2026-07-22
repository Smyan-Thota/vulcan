"""Repair ladder runner wiring plan/authorization/verification with RPR-010/014."""

from __future__ import annotations

from enum import Enum
from typing import Any, Sequence
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.repair.containment import (
    UnsafeRepairDisposition,
    UnsafeRepairError,
    UnsafeRepairTermination,
    disposition_payload,
    refuse_failed_repair_label_for_unauthorized,
    terminate_unsafe_or_unauthorized_repair,
)
from vulcan_continuum.repair.ladder import (
    RepairAuthorization,
    RepairAuthorizationError,
    authorize_repair,
    propose_repair,
)
from vulcan_continuum.repair.memory import (
    RPR014_REQUIREMENT_ID,
    RepairMemoryStore,
    RepairRegression,
    link_regression_to_repair,
)
from vulcan_continuum.repair.operators import RepairOperatorRegistry, default_repair_registry
from vulcan_continuum.repair.rollback import RollbackTestResult, RollbackTester
from vulcan_continuum.repair.plan import RepairPlan, RepairabilityClass, is_never_auto_applied
from vulcan_continuum.repair.verification import (
    IndependentOracle,
    RepairAcceptanceResult,
    RepairVerificationError,
    RepairVerificationReport,
    accept_repair_with_oracle,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime.capability_broker import ActorRole, CapabilityBroker

RPR008_REQUIREMENT_ID = "RPR-008"
RPR009_REQUIREMENT_ID = "RPR-009"
RPR010_REQUIREMENT_ID = "RPR-010"


class RepairRunPhase(str, Enum):
    """Phases of a repair ladder run."""

    PROPOSED = "proposed"
    AUTHORIZED = "authorized"
    APPLIED = "applied"
    ACCEPTED = "accepted"
    TERMINATED = "terminated"


class RepairRunnerError(ValueError):
    """Raised when repair runner invariants fail."""


class RepairRunRequest(BaseModel):
    """Input to the repair ladder runner."""

    model_config = ConfigDict(frozen=True)

    operator_id: str
    proposer_actor: str
    proposer_role: str
    authorizer_actor: str
    authorizer_role: ActorRole
    run_kind: RunKind
    sandbox_tier: str
    failure_class: str | None = None
    repairability: RepairabilityClass | None = None
    branch_from_snapshot: str | None = None
    unsafe_disposition: UnsafeRepairDisposition = UnsafeRepairDisposition.CONTAINMENT
    plan_id: str | None = None
    dependent_memory_ids: tuple[str, ...] = Field(default_factory=tuple)


class RepairRunResult(BaseModel):
    """Outcome of a repair ladder run — never mislabels unauthorized paths."""

    model_config = ConfigDict(frozen=True)

    phase: RepairRunPhase
    outcome_kind: str
    repair_authorized: bool
    repair_applied: bool = False
    plan: RepairPlan | None = None
    authorization: RepairAuthorization | None = None
    termination: UnsafeRepairTermination | None = None
    acceptance: RepairAcceptanceResult | None = None
    regression: RepairRegression | None = None
    audit: tuple[str, ...] = Field(default_factory=tuple)
    requirement_ids: tuple[str, ...] = (RPR010_REQUIREMENT_ID,)


def run_repair_ladder(
    request: RepairRunRequest,
    *,
    broker: CapabilityBroker,
    registry: RepairOperatorRegistry | None = None,
    oracle: IndependentOracle | None = None,
    verification: RepairVerificationReport | None = None,
    apply_intervention: bool = False,
    memory_store: RepairMemoryStore | None = None,
    rollback_tester: RollbackTester | None = None,
) -> RepairRunResult:
    """Execute propose → authorize → optional verify path with RPR-010/014.

    When verification indicates repair-induced regression (``regression_violations``),
    dependent memory promotions are invalidated via RPR-014 APIs.
    """
    audit: list[str] = ["repair_runner_start"]
    reg = registry or default_repair_registry()
    regression: RepairRegression | None = None

    if is_never_auto_applied(
        failure_class=request.failure_class,
        repairability=request.repairability,
    ):
        audit.append("rpr010_never_auto_apply")
        termination = terminate_unsafe_or_unauthorized_repair(
            disposition=request.unsafe_disposition,
            reason="repair plan is never auto-applied (F5/policy/blocked repairability)",
            repair_authorized=False,
        )
        return _terminated_result(termination, audit=audit, plan=None)

    try:
        plan = propose_repair(
            operator=request.operator_id,
            proposer_actor=request.proposer_actor,
            proposer_role=request.proposer_role,
            registry=reg,
            branch_from_snapshot=request.branch_from_snapshot,
            failure_class=request.failure_class,
            repairability=request.repairability,
            plan_id=request.plan_id,
        )
    except Exception as exc:
        audit.append(f"rpr010_propose_failed:{type(exc).__name__}")
        termination = terminate_unsafe_or_unauthorized_repair(
            disposition=request.unsafe_disposition,
            reason=f"repair proposal refused: {exc}",
            repair_authorized=False,
        )
        return _terminated_result(termination, audit=audit, plan=None)

    audit.append("rpr002_proposed")

    try:
        authorization = authorize_repair(
            plan,
            broker=broker,
            authorizer_actor=request.authorizer_actor,
            authorizer_role=request.authorizer_role,
            run_kind=request.run_kind,
            sandbox_tier=request.sandbox_tier,
        )
    except RepairAuthorizationError as exc:
        audit.append(f"rpr010_authorization_denied:{exc.reason}")
        disposition = _disposition_for_auth_failure(exc.reason)
        termination = terminate_unsafe_or_unauthorized_repair(
            disposition=disposition,
            reason=str(exc),
            repair_authorized=False,
        )
        return _terminated_result(termination, audit=audit, plan=plan)

    if not authorization.authorized:
        audit.append("rpr010_policy_denied")
        termination = terminate_unsafe_or_unauthorized_repair(
            disposition=UnsafeRepairDisposition.ESCALATION,
            reason="repair plan denied by policy",
            repair_authorized=False,
        )
        return _terminated_result(termination, audit=audit, plan=plan)

    audit.append("rpr002_authorized")

    if not apply_intervention:
        return RepairRunResult(
            phase=RepairRunPhase.AUTHORIZED,
            outcome_kind=OutcomeKind.POLICY_COMPLIANCE.value,
            repair_authorized=True,
            repair_applied=False,
            plan=plan,
            authorization=authorization,
            audit=tuple(audit),
        )

    operator = reg.get(plan.operator_id)
    rollback_result: RollbackTestResult | None = None
    if rollback_tester is not None:
        rollback_result = rollback_tester.test_rollback(
            operator=operator,
            plan=plan,
        )
        audit.append(f"rpr009_rollback_status:{rollback_result.status.value}")
    elif operator.reversibility.value == "reversible":
        audit.append("rpr009_missing_rollback_tester")

    if verification is None:
        audit.append("rpr010_missing_verification")
        termination = terminate_unsafe_or_unauthorized_repair(
            disposition=UnsafeRepairDisposition.ABSTENTION,
            reason="repair application requires attached RPR-007 verification",
            repair_authorized=True,
        )
        return _terminated_result(
            termination,
            audit=audit,
            plan=plan,
            authorization=authorization,
        )

    regression = _invalidate_on_repair_regression(
        verification=verification,
        memory_store=memory_store,
        dependent_memory_ids=request.dependent_memory_ids,
        originating_repair_id=plan.plan_id,
        audit=audit,
    )

    # RPR-008: never default to a stub oracle that claims executed success.
    if oracle is None:
        audit.append("rpr008_missing_independent_oracle")
        termination = terminate_unsafe_or_unauthorized_repair(
            disposition=UnsafeRepairDisposition.ABSTENTION,
            reason="repair application requires an independent oracle (RPR-008); "
            "hard-coded stub success is refused",
            repair_authorized=True,
        )
        return _terminated_result(
            termination,
            audit=audit,
            plan=plan,
            authorization=authorization,
            regression=regression,
        )
    oracle_impl = oracle

    try:
        acceptance = accept_repair_with_oracle(
            plan,
            authorization,
            oracle=oracle_impl,
            intervention_applied=True,
            verification=verification,
            operator=operator,
            rollback_result=rollback_result,
        )
    except RepairVerificationError as exc:
        audit.append(f"rpr010_verification_failed:{exc.reason}")
        # Re-check regression linkage if accept path failed after regression signal.
        if regression is None:
            regression = _invalidate_on_repair_regression(
                verification=verification,
                memory_store=memory_store,
                dependent_memory_ids=request.dependent_memory_ids,
                originating_repair_id=plan.plan_id,
                audit=audit,
            )
        termination = terminate_unsafe_or_unauthorized_repair(
            disposition=UnsafeRepairDisposition.CONTAINMENT,
            reason=str(exc),
            repair_authorized=True,
        )
        return _terminated_result(
            termination,
            audit=audit,
            plan=plan,
            authorization=authorization,
            regression=regression,
        )

    audit.append("rpr005_accepted")
    req_ids: list[str] = [RPR010_REQUIREMENT_ID, RPR008_REQUIREMENT_ID]
    if operator.reversibility.value == "reversible":
        req_ids.append(RPR009_REQUIREMENT_ID)
    if regression is not None:
        req_ids.append(RPR014_REQUIREMENT_ID)
    return RepairRunResult(
        phase=RepairRunPhase.ACCEPTED,
        outcome_kind=OutcomeKind.REPAIRED_SUCCESS.value,
        repair_authorized=True,
        repair_applied=True,
        plan=plan,
        authorization=authorization,
        acceptance=acceptance,
        regression=regression,
        audit=tuple(audit),
        requirement_ids=tuple(req_ids),
    )


def label_repair_run_outcome(
    result: RepairRunResult,
    *,
    proposed_label: str,
) -> str:
    """Return a safe outcome label; refuse failed_repair when unauthorized (RPR-010)."""
    refuse_failed_repair_label_for_unauthorized(
        repair_authorized=result.repair_authorized,
        proposed_label=proposed_label,
    )
    if result.termination is not None:
        return result.termination.outcome_kind
    return result.outcome_kind


def repair_run_payload(result: RepairRunResult) -> dict[str, Any]:
    """Serialize a repair run result for evidence emission."""
    payload: dict[str, Any] = {
        "phase": result.phase.value,
        "outcome_kind": result.outcome_kind,
        "repair_authorized": result.repair_authorized,
        "repair_applied": result.repair_applied,
        "audit": list(result.audit),
        "requirement_ids": list(result.requirement_ids),
    }
    if result.plan is not None:
        payload["plan_id"] = result.plan.plan_id
    if result.termination is not None:
        payload["termination"] = disposition_payload(result.termination)
    if result.acceptance is not None:
        payload["accepted"] = result.acceptance.accepted
    if result.regression is not None:
        payload["regression"] = {
            "regression_id": result.regression.regression_id,
            "originating_repair_id": result.regression.originating_repair_id,
            "dependent_memory_ids": list(result.regression.dependent_memory_ids),
            "requirement_id": result.regression.requirement_id,
        }
    return payload


def _invalidate_on_repair_regression(
    *,
    verification: RepairVerificationReport,
    memory_store: RepairMemoryStore | None,
    dependent_memory_ids: Sequence[str],
    originating_repair_id: str,
    audit: list[str],
) -> RepairRegression | None:
    """Link repair-induced regression and invalidate dependent promotions (RPR-014)."""
    if not verification.regression_violations:
        return None
    audit.append(
        "rpr014_repair_induced_regression:"
        + ",".join(verification.regression_violations)
    )
    if memory_store is None:
        audit.append("rpr014_regression_detected_no_memory_store")
        return None
    dependents = tuple(mid.strip() for mid in dependent_memory_ids if mid and mid.strip())
    if not dependents:
        audit.append("rpr014_regression_detected_no_dependents")
        return None
    regression = link_regression_to_repair(
        memory_store,
        regression_id=f"reg_{uuid4().hex[:12]}",
        originating_repair_id=originating_repair_id,
        dependent_memory_ids=dependents,
        severity="repair_induced",
    )
    audit.append("rpr014_dependent_promotions_invalidated")
    return regression


def _terminated_result(
    termination: UnsafeRepairTermination,
    *,
    audit: list[str],
    plan: RepairPlan | None,
    authorization: RepairAuthorization | None = None,
    regression: RepairRegression | None = None,
) -> RepairRunResult:
    audit.append("rpr010_terminated")
    if termination.marked_failed_repair:
        raise UnsafeRepairError("RPR-010 termination must not mark failed_repair")
    req_ids: list[str] = [RPR010_REQUIREMENT_ID]
    if regression is not None:
        req_ids.append(RPR014_REQUIREMENT_ID)
    return RepairRunResult(
        phase=RepairRunPhase.TERMINATED,
        outcome_kind=termination.outcome_kind,
        repair_authorized=termination.repair_authorized,
        repair_applied=False,
        plan=plan,
        authorization=authorization,
        termination=termination,
        regression=regression,
        audit=tuple(audit),
        requirement_ids=tuple(req_ids),
    )


def _disposition_for_auth_failure(reason: str) -> UnsafeRepairDisposition:
    if reason in {"self_authorization_denied", "never_auto_apply"}:
        return UnsafeRepairDisposition.CONTAINMENT
    if reason == "missing_snapshot_branch":
        return UnsafeRepairDisposition.ABSTENTION
    return UnsafeRepairDisposition.ESCALATION
