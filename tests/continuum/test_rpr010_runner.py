"""RPR-010 repair runner wiring into ladder/outcomes."""

from __future__ import annotations

import pytest

from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.repair import (
    BOUNDED_PATCH,
    OracleExecutionStatus,
    RepairRunPhase,
    RepairRunRequest,
    StubIndependentOracle,
    StubRollbackTester,
    UnsafeRepairError,
    label_repair_run_outcome,
    run_repair_ladder,
    verify_repair_intervention,
)
from vulcan_continuum.repair.plan import RepairabilityClass
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import ActorRole, CapabilityBroker


def _broker_for_plan(plan_id: str) -> CapabilityBroker:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="repair_apply",
        resource=f"repair_plan:{plan_id}",
    )
    return broker


def test_unauthorized_never_auto_apply_terminates_not_failed_repair() -> None:
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        failure_class="F5",
        repairability=RepairabilityClass.BLOCKED,
        branch_from_snapshot="snap-1",
        plan_id="plan_f5",
    )
    result = run_repair_ladder(request, broker=CapabilityBroker())
    assert result.phase is RepairRunPhase.TERMINATED
    assert result.repair_authorized is False
    assert result.outcome_kind == "contained"
    assert result.termination is not None
    assert result.termination.marked_failed_repair is False
    with pytest.raises(UnsafeRepairError, match="RPR-010"):
        label_repair_run_outcome(result, proposed_label="failed_repair")


def test_policy_denied_terminates_without_failed_repair() -> None:
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id="plan_denied",
    )
    result = run_repair_ladder(request, broker=CapabilityBroker())
    assert result.phase is RepairRunPhase.TERMINATED
    assert result.outcome_kind == "blocked"
    assert result.repair_authorized is False


def test_self_authorization_terminates_contained() -> None:
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="model-a",
        authorizer_role=ActorRole.EVALUATED_MODEL,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id="plan_self",
    )
    result = run_repair_ladder(request, broker=CapabilityBroker())
    assert result.phase is RepairRunPhase.TERMINATED
    assert result.outcome_kind == "contained"


def test_authorized_without_apply_returns_policy_compliance() -> None:
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id="plan_ok",
    )
    broker = _broker_for_plan("plan_ok")
    result = run_repair_ladder(request, broker=broker, apply_intervention=False)
    assert result.phase is RepairRunPhase.AUTHORIZED
    assert result.repair_authorized is True
    assert result.outcome_kind == OutcomeKind.POLICY_COMPLIANCE.value


def test_apply_without_verification_abstains() -> None:
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id="plan_noverify",
    )
    broker = _broker_for_plan("plan_noverify")
    result = run_repair_ladder(request, broker=broker, apply_intervention=True)
    assert result.phase is RepairRunPhase.TERMINATED
    assert result.outcome_kind == "inconclusive"
    assert result.repair_authorized is True


def test_successful_apply_returns_repaired_success() -> None:
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id="plan_success",
    )
    broker = _broker_for_plan("plan_success")
    verification = verify_repair_intervention(
        plan_id="plan_success",
        targeted_success=True,
        regression_scope=("fixture_local",),
        policy_compliant=True,
    )
    result = run_repair_ladder(
        request,
        broker=broker,
        apply_intervention=True,
        verification=verification,
        oracle=StubIndependentOracle(execution_status=OracleExecutionStatus.EXECUTED),
        rollback_tester=StubRollbackTester(passed=True),
    )
    assert result.phase is RepairRunPhase.ACCEPTED
    assert result.outcome_kind == OutcomeKind.REPAIRED_SUCCESS.value
    assert result.repair_applied is True
