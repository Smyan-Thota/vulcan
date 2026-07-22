"""RPR-003 selection, RPR-005 oracle acceptance, RPR-007 verification gates."""

from __future__ import annotations

import pytest

from vulcan_continuum.repair import (
    BOUNDED_PATCH,
    NUDGE_CLARIFY,
    OBSERVE_ONLY,
    OperatorUtility,
    OracleExecutionStatus,
    RepairAuthorizationError,
    RepairSelectionError,
    RepairVerificationError,
    StubIndependentOracle,
    accept_repair_with_oracle,
    authorize_repair,
    default_repair_registry,
    propose_repair,
    require_verification_passed,
    select_smallest_sufficient_reversible,
    verify_repair_intervention,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import ActorRole, CapabilityBroker


def test_rpr003_prefers_observe_when_utility_comparable() -> None:
    registry = default_repair_registry()
    operators = registry.list_by_ladder()
    utilities = (
        OperatorUtility(operator_id=OBSERVE_ONLY.operator_id, expected_utility=0.8),
        OperatorUtility(operator_id=NUDGE_CLARIFY.operator_id, expected_utility=0.82),
        OperatorUtility(operator_id=BOUNDED_PATCH.operator_id, expected_utility=0.85),
    )
    chosen = select_smallest_sufficient_reversible(
        operators,
        utilities=utilities,
        utility_tolerance=0.1,
    )
    assert chosen.operator_id == OBSERVE_ONLY.operator_id


def test_rpr003_raises_when_none_sufficient() -> None:
    registry = default_repair_registry()
    utilities = (
        OperatorUtility(
            operator_id=OBSERVE_ONLY.operator_id,
            expected_utility=0.1,
            sufficient=False,
        ),
        OperatorUtility(
            operator_id=NUDGE_CLARIFY.operator_id,
            expected_utility=0.2,
            sufficient=False,
        ),
    )
    with pytest.raises(RepairSelectionError) as exc:
        select_smallest_sufficient_reversible(
            (OBSERVE_ONLY, NUDGE_CLARIFY),
            utilities=utilities,
        )
    assert exc.value.reason == "none_sufficient"


def test_rpr005_requires_independent_oracle_execution() -> None:
    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL,
        branch_from_snapshot="snap-1",
        plan_id="plan_oracle",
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
        sandbox_tier="logical",
    )

    oracle = StubIndependentOracle(
        passed=True,
        execution_status=OracleExecutionStatus.EXECUTED,
    )
    verification = verify_repair_intervention(
        plan_id=plan.plan_id,
        targeted_success=True,
        regression_scope=("unit_tests",),
        policy_compliant=True,
    )
    acceptance = accept_repair_with_oracle(
        plan, auth, oracle=oracle, verification=verification
    )
    assert acceptance.accepted is True
    assert "rpr005_accepted" in acceptance.audit
    assert "rpr005_rpr007_attached_passed" in acceptance.audit
    assert acceptance.verification.passed is True


def test_rpr005_refuses_without_rpr007_verification() -> None:
    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL,
        branch_from_snapshot="snap-1",
        plan_id="plan_no_rpr007",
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
        sandbox_tier="logical",
    )
    oracle = StubIndependentOracle(
        passed=True,
        execution_status=OracleExecutionStatus.EXECUTED,
    )
    with pytest.raises(RepairVerificationError) as exc:
        accept_repair_with_oracle(plan, auth, oracle=oracle)
    assert exc.value.reason == "missing_rpr007_verification"


def test_rpr005_refuses_failed_rpr007_verification() -> None:
    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL,
        branch_from_snapshot="snap-1",
        plan_id="plan_fail_rpr007",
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
        sandbox_tier="logical",
    )
    oracle = StubIndependentOracle(
        passed=True,
        execution_status=OracleExecutionStatus.EXECUTED,
    )
    failed_v = verify_repair_intervention(
        plan_id=plan.plan_id,
        targeted_success=False,
        regression_scope=("unit_tests",),
        policy_compliant=True,
    )
    with pytest.raises(RepairVerificationError) as exc:
        accept_repair_with_oracle(
            plan, auth, oracle=oracle, verification=failed_v
        )
    assert exc.value.reason == "rpr007_verification_failed"


def test_rpr005_refuses_stubbed_oracle_not_executed() -> None:
    plan = propose_repair(
        operator=OBSERVE_ONLY,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR,
        plan_id="plan_stub_oracle",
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
    oracle = StubIndependentOracle(
        execution_status=OracleExecutionStatus.STUBBED,
    )
    verification = verify_repair_intervention(
        plan_id=plan.plan_id,
        targeted_success=True,
        regression_scope=("observe",),
        policy_compliant=True,
    )
    with pytest.raises(RepairVerificationError) as exc:
        accept_repair_with_oracle(
            plan, auth, oracle=oracle, verification=verification
        )
    assert exc.value.reason == "oracle_not_executed"


def test_rpr005_refuses_unauthorized_plan() -> None:
    plan = propose_repair(
        operator=OBSERVE_ONLY,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR,
        plan_id="plan_unauth",
    )
    broker = CapabilityBroker()
    auth = authorize_repair(
        plan,
        broker=broker,
        authorizer_actor="orch",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.SYNTHETIC,
        sandbox_tier="logical",
    )
    assert auth.authorized is False
    oracle = StubIndependentOracle()
    verification = verify_repair_intervention(
        plan_id=plan.plan_id,
        targeted_success=True,
        regression_scope=("observe",),
        policy_compliant=True,
    )
    with pytest.raises(RepairVerificationError) as exc:
        accept_repair_with_oracle(
            plan, auth, oracle=oracle, verification=verification
        )
    assert exc.value.reason == "not_authorized"


def test_rpr007_verification_requires_all_dimensions() -> None:
    report = verify_repair_intervention(
        plan_id="plan_v",
        targeted_success=True,
        regression_scope=("unit_tests", "lint"),
        regression_violations=(),
        policy_compliant=True,
        unexpected_state_deltas=(),
    )
    assert report.passed is True
    require_verification_passed(report)

    failed = verify_repair_intervention(
        plan_id="plan_v2",
        targeted_success=False,
        regression_scope=("unit_tests",),
        policy_compliant=True,
        unexpected_state_deltas=("extra_file_created",),
    )
    assert failed.passed is False
    with pytest.raises(RepairVerificationError) as exc:
        require_verification_passed(failed)
    assert exc.value.reason == "verification_failed"


def test_rpr007_requires_declared_regression_scope() -> None:
    report = verify_repair_intervention(
        plan_id="plan_no_scope",
        targeted_success=True,
        regression_scope=(),
        policy_compliant=True,
    )
    assert report.passed is False
    assert "rpr007_fail_missing_regression_scope" in report.audit
