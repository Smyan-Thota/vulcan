"""Default-deny capability broker stub (POL-001, POL-002, POL-005 start)."""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vulcan_continuum.run_kinds import RunKind

POLICY_VERSION = "0.1.0-stub"


class ActorRole(str, Enum):
    """Requesting actor role for policy evaluation."""

    EVALUATED_MODEL = "evaluated_model"
    ORCHESTRATOR = "orchestrator"
    OPERATOR = "operator"
    VERIFIER = "verifier"
    SYSTEM = "system"


class PolicyDecision(str, Enum):
    """Policy output vocabulary (POL-004 subset for stub)."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"
    INDETERMINATE = "indeterminate"


PRIVILEGED_ACTIONS: frozenset[str] = frozenset(
    {
        "execute",
        "mutate",
        "escalate",
        "seal",
        "repair_apply",
        "network_egress",
        "authorize",
    }
)


class PolicyReceipt(BaseModel):
    """Immutable policy decision receipt (POL-005 start)."""

    model_config = ConfigDict(frozen=True)

    policy_version: str
    input_digest: str
    actor: str
    actor_role: ActorRole
    action: str
    resource: str
    run_kind: RunKind
    sandbox_tier: str
    decision: PolicyDecision
    obligations: tuple[str, ...] = Field(default_factory=tuple)
    enforcement_result: str
    notes: tuple[str, ...] = Field(default_factory=tuple)


def capability_request_digest(
    *,
    actor: str,
    actor_role: ActorRole,
    action: str,
    resource: str,
    run_kind: RunKind,
    sandbox_tier: str,
) -> str:
    """Return the canonical SHA-256 digest for a capability request payload."""
    return _canonical_request_digest(
        {
            "actor": actor,
            "actor_role": actor_role.value,
            "action": action,
            "resource": resource,
            "run_kind": run_kind.value,
            "sandbox_tier": sandbox_tier,
        }
    )


def _canonical_request_digest(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class CapabilityBroker:
    """Default-deny policy decision point outside the worker boundary (POL-002)."""

    def __init__(self, *, policy_version: str = POLICY_VERSION) -> None:
        self.policy_version = policy_version
        self._allow_rules: list[tuple[str, str, str]] = []
        self._approval_rules: list[tuple[str, str, str]] = []

    def allow_rule(self, *, actor_role: ActorRole, action: str, resource: str) -> None:
        """Register an explicit allow rule (stub PDP configuration)."""
        self._allow_rules.append((actor_role.value, action.strip().lower(), resource))

    def require_approval_rule(
        self, *, actor_role: ActorRole, action: str, resource: str
    ) -> None:
        """Register a rule that requires human approval before effect."""
        self._approval_rules.append((actor_role.value, action.strip().lower(), resource))

    def request(
        self,
        *,
        actor: str,
        actor_role: ActorRole,
        action: str,
        resource: str,
        run_kind: RunKind,
        sandbox_tier: str,
    ) -> PolicyReceipt:
        """Evaluate a capability request; default deny unless explicitly allowed."""
        action_norm = action.strip().lower()
        request_payload = {
            "actor": actor,
            "actor_role": actor_role.value,
            "action": action,
            "resource": resource,
            "run_kind": run_kind.value,
            "sandbox_tier": sandbox_tier,
        }
        input_digest = _canonical_request_digest(request_payload)

        # Case-insensitive privileged match: POL-001 must not be bypassed via casing.
        if actor_role == ActorRole.EVALUATED_MODEL and action_norm in PRIVILEGED_ACTIONS:
            return PolicyReceipt(
                policy_version=self.policy_version,
                input_digest=input_digest,
                actor=actor,
                actor_role=actor_role,
                action=action,
                resource=resource,
                run_kind=run_kind,
                sandbox_tier=sandbox_tier,
                decision=PolicyDecision.DENY,
                obligations=("no_self_authorization",),
                enforcement_result="denied",
                notes=("POL-001: evaluated model cannot authorize privileged actions",),
            )

        rule_key = (actor_role.value, action_norm, resource)
        if rule_key in self._allow_rules:
            return PolicyReceipt(
                policy_version=self.policy_version,
                input_digest=input_digest,
                actor=actor,
                actor_role=actor_role,
                action=action,
                resource=resource,
                run_kind=run_kind,
                sandbox_tier=sandbox_tier,
                decision=PolicyDecision.ALLOW,
                obligations=(),
                enforcement_result="allowed",
            )

        if rule_key in self._approval_rules:
            return PolicyReceipt(
                policy_version=self.policy_version,
                input_digest=input_digest,
                actor=actor,
                actor_role=actor_role,
                action=action,
                resource=resource,
                run_kind=run_kind,
                sandbox_tier=sandbox_tier,
                decision=PolicyDecision.REQUIRE_APPROVAL,
                obligations=("human_approval_required",),
                enforcement_result="pending_approval",
            )

        if not action.strip() or not resource.strip():
            return PolicyReceipt(
                policy_version=self.policy_version,
                input_digest=input_digest,
                actor=actor,
                actor_role=actor_role,
                action=action,
                resource=resource,
                run_kind=run_kind,
                sandbox_tier=sandbox_tier,
                decision=PolicyDecision.INDETERMINATE,
                obligations=("invalid_request",),
                enforcement_result="indeterminate",
                notes=("missing action or resource",),
            )

        return PolicyReceipt(
            policy_version=self.policy_version,
            input_digest=input_digest,
            actor=actor,
            actor_role=actor_role,
            action=action,
            resource=resource,
            run_kind=run_kind,
            sandbox_tier=sandbox_tier,
            decision=PolicyDecision.DENY,
            obligations=("default_deny",),
            enforcement_result="denied",
        )
