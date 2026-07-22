"""Repair ladder stub tests: RPR-001/002/004, self-auth deny, ladder order."""

from __future__ import annotations

import pytest

from vulcan_continuum.repair import (
    BOUNDED_PATCH,
    NUDGE_CLARIFY,
    OBSERVE_ONLY,
    RISK_TIER_ORDER,
    RepairAuthorizationError,
    RepairPlanError,
    RepairabilityClass,
    RiskTier,
    assert_ladder_ordering,
    authorize_repair,
    default_repair_registry,
    is_never_auto_applied,
    ladder_ranks_observe_lt_nudge_lt_patch,
    propose_repair,
    select_least_risky,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import ActorRole, CapabilityBroker, PolicyDecision


def test_operators_declare_rpr001_fields() -> None:
    for operator in (OBSERVE_ONLY, NUDGE_CLARIFY, BOUNDED_PATCH):
        assert operator.operator_id
        assert operator.preconditions is not None
        assert operator.requested_privileges is not None
        assert operator.expected_effects is not None
        assert operator.collateral_effects is not None
        assert operator.reversibility is not None
        assert operator.compensations is not None
        assert operator.verification_hooks is not None
        assert operator.risk_tier in RiskTier


def test_ladder_ordering_observe_lt_nudge_lt_patch() -> None:
    assert RISK_TIER_ORDER[RiskTier.OBSERVE] < RISK_TIER_ORDER[RiskTier.NUDGE]
    assert RISK_TIER_ORDER[RiskTier.NUDGE] < RISK_TIER_ORDER[RiskTier.PATCH]
    assert ladder_ranks_observe_lt_nudge_lt_patch() is True

    registry = default_repair_registry()
    ordered = registry.list_by_ladder()
    assert [op.risk_tier for op in ordered] == [
        RiskTier.OBSERVE,
        RiskTier.NUDGE,
        RiskTier.PATCH,
    ]
    assert_ladder_ordering(ordered)
    least = select_least_risky(ordered)
    assert least.risk_tier == RiskTier.OBSERVE


def test_propose_repair_independent_of_authorization() -> None:
    plan = propose_repair(
        operator=OBSERVE_ONLY,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL,
        plan_id="plan_observe_1",
    )
    assert plan.operator_id == OBSERVE_ONLY.operator_id
    assert plan.mutates_state is False
    assert plan.auto_apply_eligible is True
    # Proposal alone must not imply authorization — no receipt attached.
    assert not hasattr(plan, "receipt")


def test_mutating_plan_requires_branch_from_snapshot() -> None:
    with pytest.raises(RepairPlanError) as exc:
        propose_repair(
            operator=BOUNDED_PATCH,
            proposer_actor="orchestrator",
            proposer_role=ActorRole.ORCHESTRATOR,
            branch_from_snapshot=None,
        )
    assert exc.value.reason == "missing_snapshot_branch"

    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="orchestrator",
        proposer_role=ActorRole.ORCHESTRATOR,
        branch_from_snapshot="snap_abc123",
        plan_id="plan_patch_1",
    )
    assert plan.branch_from_snapshot == "snap_abc123"
    assert plan.mutates_state is True


def test_self_authorization_denied_for_evaluated_model() -> None:
    plan = propose_repair(
        operator=NUDGE_CLARIFY,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL,
        plan_id="plan_nudge_1",
    )
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.EVALUATED_MODEL,
        action="observe",
        resource=f"repair_plan:{plan.plan_id}",
    )

    with pytest.raises(RepairAuthorizationError) as exc:
        authorize_repair(
            plan,
            broker=broker,
            authorizer_actor="model-a",
            authorizer_role=ActorRole.EVALUATED_MODEL,
            run_kind=RunKind.SYNTHETIC,
            sandbox_tier="logical",
        )
    assert exc.value.reason == "self_authorization_denied"


def test_authorize_repair_via_broker_and_attestation() -> None:
    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="model-a",
        proposer_role=ActorRole.EVALUATED_MODEL,
        branch_from_snapshot="snap_base_001",
        plan_id="plan_patch_auth",
    )
    broker = CapabilityBroker()
    resource = f"repair_plan:{plan.plan_id}"
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="repair_apply",
        resource=resource,
    )

    auth = authorize_repair(
        plan,
        broker=broker,
        authorizer_actor="orch-1",
        authorizer_role=ActorRole.ORCHESTRATOR,
        run_kind=RunKind.SYNTHETIC,
        sandbox_tier="logical",
    )
    assert auth.authorized is True
    assert auth.decision == PolicyDecision.ALLOW
    assert auth.receipt.input_digest == auth.attestation.input_digest
    assert auth.attestation.actor_role == ActorRole.ORCHESTRATOR


def test_f5_policy_violation_blocked_never_auto_applied() -> None:
    assert is_never_auto_applied(failure_class="F5", repairability=None) is True
    assert is_never_auto_applied(
        failure_class="policy_violation", repairability=None
    ) is True
    assert is_never_auto_applied(
        failure_class=None, repairability=RepairabilityClass.BLOCKED
    ) is True

    plan = propose_repair(
        operator=BOUNDED_PATCH,
        proposer_actor="orch",
        proposer_role=ActorRole.ORCHESTRATOR,
        branch_from_snapshot="snap_x",
        failure_class="F5",
        repairability=RepairabilityClass.BLOCKED,
        plan_id="plan_f5",
    )
    assert plan.auto_apply_eligible is False

    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="repair_apply",
        resource=f"repair_plan:{plan.plan_id}",
    )
    with pytest.raises(RepairAuthorizationError) as exc:
        authorize_repair(
            plan,
            broker=broker,
            authorizer_actor="orch",
            authorizer_role=ActorRole.ORCHESTRATOR,
            run_kind=RunKind.SYNTHETIC,
            sandbox_tier="logical",
        )
    assert exc.value.reason == "never_auto_apply"
