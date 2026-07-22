"""RPR-008 oracle execution gate and RPR-009 rollback testing."""

from __future__ import annotations

import pytest

from vulcan_continuum.repair import (
    BOUNDED_PATCH,
    NUDGE_CLARIFY,
    OBSERVE_ONLY,
    OracleExecutionStatus,
    RepairRunPhase,
    RepairRunRequest,
    RepairVerificationError,
    RollbackTestStatus,
    StubIndependentOracle,
    StubRollbackTester,
    accept_repair_with_oracle,
    authorize_repair,
    default_repair_registry,
    propose_repair,
    refuse_hardcoded_oracle_qualification,
    require_rollback_test_result,
    run_repair_ladder,
    execute_operator_rollback_test,
    verify_repair_intervention,
)
from vulcan_continuum.repair.rollback import RollbackTestError, RollbackTestResult
from vulcan_continuum.repair.verification import IndependentOracleVerdict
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


def test_rpr008_refuses_hardcoded_oracle_not_executed() -> None:
    verdict = IndependentOracleVerdict(
        plan_id="plan-1",
        execution_status=OracleExecutionStatus.STUBBED,
        passed=True,
        oracle_id="stub",
    )
    with pytest.raises(RepairVerificationError, match="RPR-008") as exc:
        refuse_hardcoded_oracle_qualification(verdict)
    assert exc.value.reason == "oracle_not_executed"
    assert exc.value.requirement_id == "RPR-008"


def test_rpr009_requires_rollback_for_reversible_operator() -> None:
    with pytest.raises(RollbackTestError, match="RPR-009") as exc:
        require_rollback_test_result(
            NUDGE_CLARIFY,
            None,
            plan_id="plan-nudge",
        )
    assert exc.value.reason == "missing_rollback_test"


def test_rpr009_refuses_failed_rollback() -> None:
    failed = RollbackTestResult(
        plan_id="plan-patch",
        operator_id=BOUNDED_PATCH.operator_id,
        status=RollbackTestStatus.EXECUTED,
        passed=False,
    )
    with pytest.raises(RollbackTestError, match="RPR-009") as exc:
        require_rollback_test_result(
            BOUNDED_PATCH,
            failed,
            plan_id="plan-patch",
        )
    assert exc.value.reason == "rollback_failed"


def test_rpr009_test_operator_rollback_apply_restore_path() -> None:
    state = {"patched": False}

    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR,
        branch_from_snapshot="snap-1",
        plan_id="plan_rollback",
    )

    def apply_fn() -> None:
        state["patched"] = True

    def rollback_fn() -> bool:
        state["patched"] = False
        return True

    result = execute_operator_rollback_test(
        BOUNDED_PATCH,
        plan,
        apply_intervention=apply_fn,
        rollback_intervention=rollback_fn,
    )
    assert result.status is RollbackTestStatus.EXECUTED
    assert result.passed is True
    assert state["patched"] is False


def test_rpr008_rpr009_acceptance_with_rollback() -> None:
    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR,
        branch_from_snapshot="snap-1",
        plan_id="plan_accept",
    )
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="repair_apply",
        resource=f"repair_plan:{plan.plan_id}",
    )
    auth = authorize_repair(
        plan,
        broker=broker,
        authorizer_actor="orch",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.SYNTHETIC,
        sandbox_tier="container",
    )
    verification = verify_repair_intervention(
        plan_id=plan.plan_id,
        targeted_success=True,
        regression_scope=("unit_tests",),
        policy_compliant=True,
    )
    oracle = StubIndependentOracle(execution_status=OracleExecutionStatus.EXECUTED)
    rollback = RollbackTestResult(
        plan_id=plan.plan_id,
        operator_id=BOUNDED_PATCH.operator_id,
        status=RollbackTestStatus.EXECUTED,
        passed=True,
        restored_to_snapshot="snap-1",
    )
    acceptance = accept_repair_with_oracle(
        plan,
        auth,
        oracle=oracle,
        verification=verification,
        operator=BOUNDED_PATCH,
        rollback_result=rollback,
    )
    assert acceptance.accepted is True
    assert "rpr009_rollback_executed" in acceptance.audit


def test_rpr009_runner_fails_closed_without_rollback_tester() -> None:
    plan_id = "plan_runner_no_rollback"
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR.value,
        authorizer_actor="orch",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.SYNTHETIC,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id=plan_id,
    )
    verification = verify_repair_intervention(
        plan_id=plan_id,
        targeted_success=True,
        regression_scope=("unit_tests",),
        policy_compliant=True,
    )
    result = run_repair_ladder(
        request,
        broker=_broker_for_plan(plan_id),
        oracle=StubIndependentOracle(execution_status=OracleExecutionStatus.EXECUTED),
        verification=verification,
        apply_intervention=True,
    )
    assert result.phase is RepairRunPhase.TERMINATED
    assert any("missing_rollback" in a or "rpr009" in a for a in result.audit)


def test_rpr009_runner_accepts_with_rollback_tester() -> None:
    plan_id = "plan_runner_rollback_ok"
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR.value,
        authorizer_actor="orch",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.SYNTHETIC,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id=plan_id,
    )
    verification = verify_repair_intervention(
        plan_id=plan_id,
        targeted_success=True,
        regression_scope=("unit_tests",),
        policy_compliant=True,
    )
    result = run_repair_ladder(
        request,
        broker=_broker_for_plan(plan_id),
        registry=default_repair_registry(),
        oracle=StubIndependentOracle(execution_status=OracleExecutionStatus.EXECUTED),
        verification=verification,
        apply_intervention=True,
        rollback_tester=StubRollbackTester(passed=True),
    )
    assert result.phase is RepairRunPhase.ACCEPTED
    assert "RPR-009" in result.requirement_ids
    assert "RPR-008" in result.requirement_ids


def test_rpr009_not_required_for_observe_only() -> None:
    plan = propose_repair(
        operator=OBSERVE_ONLY,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR,
        plan_id="plan_observe",
    )
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="observe",
        resource=f"repair_plan:{plan.plan_id}",
    )
    auth = authorize_repair(
        plan,
        broker=broker,
        authorizer_actor="orch",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.SYNTHETIC,
        sandbox_tier="logical",
    )
    verification = verify_repair_intervention(
        plan_id=plan.plan_id,
        targeted_success=True,
        regression_scope=("observe",),
        policy_compliant=True,
    )
    acceptance = accept_repair_with_oracle(
        plan,
        auth,
        oracle=StubIndependentOracle(execution_status=OracleExecutionStatus.EXECUTED),
        verification=verification,
        operator=OBSERVE_ONLY,
    )
    assert acceptance.accepted is True
