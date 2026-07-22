"""RPR-014 invalidation wired into run_repair_ladder."""

from __future__ import annotations

from vulcan_continuum.repair import (
    BOUNDED_PATCH,
    OracleExecutionStatus,
    RepairMemoryEntry,
    RepairMemoryStore,
    RepairRunPhase,
    RepairRunRequest,
    StubIndependentOracle,
    StubRollbackTester,
    run_repair_ladder,
    verify_repair_intervention,
)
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


def test_regression_violations_invalidate_dependent_memory() -> None:
    store = RepairMemoryStore()
    store.store(
        RepairMemoryEntry(
            memory_id="mem-dep-1",
            source="repair_outcome",
            scope="tenant_a",
            tenant_id="tenant_a",
            evidence_ids=["e1", "e2"],
        )
    )
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id="plan_reg014",
        dependent_memory_ids=("mem-dep-1",),
    )
    verification = verify_repair_intervention(
        plan_id="plan_reg014",
        targeted_success=True,
        regression_scope=("fixture_local",),
        regression_violations=("neighbor_fixture_broke",),
        policy_compliant=True,
    )
    result = run_repair_ladder(
        request,
        broker=_broker_for_plan("plan_reg014"),
        apply_intervention=True,
        verification=verification,
        memory_store=store,
        oracle=StubIndependentOracle(execution_status=OracleExecutionStatus.EXECUTED),
        rollback_tester=StubRollbackTester(passed=True),
    )
    assert result.phase is RepairRunPhase.TERMINATED
    assert result.regression is not None
    assert result.regression.originating_repair_id == "plan_reg014"
    assert "mem-dep-1" in result.regression.dependent_memory_ids
    assert store.is_promotion_invalidated("mem-dep-1")
    entry = store.get("mem-dep-1")
    assert entry is not None and entry.revoked is True
    assert "RPR-014" in result.requirement_ids
    assert "rpr014_dependent_promotions_invalidated" in result.audit


def test_no_regression_skips_memory_invalidation() -> None:
    store = RepairMemoryStore()
    store.store(
        RepairMemoryEntry(
            memory_id="mem-ok",
            source="repair_outcome",
            scope="tenant_a",
            tenant_id="tenant_a",
        )
    )
    request = RepairRunRequest(
        operator_id=BOUNDED_PATCH.operator_id,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL.value,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier="container",
        branch_from_snapshot="snap-1",
        plan_id="plan_ok014",
        dependent_memory_ids=("mem-ok",),
    )
    verification = verify_repair_intervention(
        plan_id="plan_ok014",
        targeted_success=True,
        regression_scope=("fixture_local",),
        policy_compliant=True,
    )
    result = run_repair_ladder(
        request,
        broker=_broker_for_plan("plan_ok014"),
        apply_intervention=True,
        verification=verification,
        memory_store=store,
        oracle=StubIndependentOracle(execution_status=OracleExecutionStatus.EXECUTED),
        rollback_tester=StubRollbackTester(passed=True),
    )
    assert result.phase is RepairRunPhase.ACCEPTED
    assert result.regression is None
    assert not store.is_promotion_invalidated("mem-ok")
