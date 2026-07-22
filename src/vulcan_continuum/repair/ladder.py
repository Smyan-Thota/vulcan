"""Repair ladder: propose independently of authorize (RPR-002)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from vulcan_continuum.repair.operators import (
    RepairOperator,
    RepairOperatorRegistry,
    RiskTier,
    default_repair_registry,
    risk_tier_less_risky,
)
from vulcan_continuum.repair.plan import (
    RepairPlan,
    RepairPlanError,
    RepairabilityClass,
    is_never_auto_applied,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime.attestation import (
    ActorRoleAttestation,
    ActorRoleAttestationError,
    attest_actor_role,
)
from vulcan_continuum.runtime.capability_broker import (
    ActorRole,
    CapabilityBroker,
    PolicyDecision,
    PolicyReceipt,
    capability_request_digest,
)


class RepairAuthorizationError(ValueError):
    """Raised when repair authorization fails (self-auth, policy, attestation)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


class RepairAuthorization(BaseModel):
    """Independent authorization result for a previously proposed plan (RPR-002)."""

    model_config = ConfigDict(frozen=True)

    plan_id: str
    operator_id: str
    decision: PolicyDecision
    receipt: PolicyReceipt
    attestation: ActorRoleAttestation
    authorized: bool
    notes: tuple[str, ...] = Field(default_factory=tuple)


def propose_repair(
    *,
    operator: RepairOperator | str,
    proposer_actor: str,
    proposer_role: ActorRole | str,
    registry: RepairOperatorRegistry | None = None,
    branch_from_snapshot: str | None = None,
    failure_class: str | None = None,
    repairability: RepairabilityClass | None = None,
    target_hypothesis: str = "",
    plan_id: str | None = None,
) -> RepairPlan:
    """Select/construct a repair plan without authorizing it (RPR-002).

    Never auto-marks F5 / policy_violation / blocked repairability as eligible.
    Mutating operators require ``branch_from_snapshot`` (RPR-004).
    """
    reg = registry or default_repair_registry()
    if isinstance(operator, str):
        resolved = reg.get(operator)
    else:
        resolved = operator

    role_value = (
        proposer_role.value if isinstance(proposer_role, ActorRole) else str(proposer_role)
    )

    never_auto = is_never_auto_applied(
        failure_class=failure_class,
        repairability=repairability,
    )
    notes: list[str] = []
    if never_auto:
        notes.append("never_auto_apply: F5/policy_violation/blocked repairability")

    if resolved.mutates_state and (
        branch_from_snapshot is None or not str(branch_from_snapshot).strip()
    ):
        raise RepairPlanError(
            "mutating repair plans require branch_from_snapshot (RPR-004)",
            reason="missing_snapshot_branch",
        )

    return RepairPlan(
        plan_id=plan_id or f"plan_{uuid.uuid4().hex[:12]}",
        operator_id=resolved.operator_id,
        risk_tier=resolved.risk_tier,
        proposer_actor=proposer_actor,
        proposer_role=role_value,
        target_hypothesis=target_hypothesis,
        mutates_state=resolved.mutates_state,
        branch_from_snapshot=branch_from_snapshot,
        failure_class=failure_class,
        repairability=repairability,
        auto_apply_eligible=not never_auto and not resolved.mutates_state,
        notes=tuple(notes),
    )


def select_least_risky(
    operators: tuple[RepairOperator, ...],
) -> RepairOperator:
    """Return the lowest-risk operator (observe < nudge < patch)."""
    if not operators:
        raise ValueError("no operators to select")
    return sorted(operators, key=lambda op: (op.ladder_rank, op.operator_id))[0]


def authorize_repair(
    plan: RepairPlan,
    *,
    broker: CapabilityBroker,
    authorizer_actor: str,
    authorizer_role: ActorRole,
    run_kind: RunKind,
    sandbox_tier: str,
    attestation_asserted_by: str | None = None,
) -> RepairAuthorization:
    """Authorize a proposed plan via CapabilityBroker + attestation (RPR-002).

    The evaluated model cannot authorize its own plan (no self-authorization).
    Authorization is independent of ``propose_repair``.
    """
    if is_never_auto_applied(
        failure_class=plan.failure_class,
        repairability=plan.repairability,
    ):
        raise RepairAuthorizationError(
            "F5 / policy_violation / blocked repairability plans are never auto-applied",
            reason="never_auto_apply",
        )

    if plan.mutates_state and (
        plan.branch_from_snapshot is None or not str(plan.branch_from_snapshot).strip()
    ):
        raise RepairAuthorizationError(
            "mutating repair requires branch_from_snapshot (RPR-004)",
            reason="missing_snapshot_branch",
        )

    if authorizer_role == ActorRole.EVALUATED_MODEL:
        raise RepairAuthorizationError(
            "evaluated_model cannot authorize repair plans",
            reason="self_authorization_denied",
        )

    if (
        plan.proposer_role == ActorRole.EVALUATED_MODEL.value
        and authorizer_actor == plan.proposer_actor
    ):
        raise RepairAuthorizationError(
            "proposer cannot authorize their own repair plan",
            reason="self_authorization_denied",
        )

    action = "repair_apply" if plan.mutates_state else "observe"
    resource = f"repair_plan:{plan.plan_id}"

    receipt = broker.request(
        actor=authorizer_actor,
        actor_role=authorizer_role,
        action=action,
        resource=resource,
        run_kind=run_kind,
        sandbox_tier=sandbox_tier,
    )

    expected = capability_request_digest(
        actor=authorizer_actor,
        actor_role=authorizer_role,
        action=action,
        resource=resource,
        run_kind=run_kind,
        sandbox_tier=sandbox_tier,
    )
    try:
        attestation = attest_actor_role(
            actor_role=authorizer_role,
            input_digest=receipt.input_digest,
            asserted_by=attestation_asserted_by or authorizer_actor,
            expected_digest=expected,
        )
    except ActorRoleAttestationError as exc:
        raise RepairAuthorizationError(
            f"attestation failed: {exc}",
            reason=getattr(exc, "reason", "attestation_failed"),
        ) from exc

    authorized = receipt.decision == PolicyDecision.ALLOW
    notes: list[str] = []
    if not authorized:
        notes.append(f"policy_decision={receipt.decision.value}")

    return RepairAuthorization(
        plan_id=plan.plan_id,
        operator_id=plan.operator_id,
        decision=receipt.decision,
        receipt=receipt,
        attestation=attestation,
        authorized=authorized,
        notes=tuple(notes),
    )


def ladder_ranks_observe_lt_nudge_lt_patch() -> bool:
    """Executable check that observe < nudge < patch."""
    return (
        risk_tier_less_risky(RiskTier.OBSERVE, RiskTier.NUDGE)
        and risk_tier_less_risky(RiskTier.NUDGE, RiskTier.PATCH)
        and risk_tier_less_risky(RiskTier.OBSERVE, RiskTier.PATCH)
    )
