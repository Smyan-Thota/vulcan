"""Emergency deny rules independent of model/provider path (POL-011)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

POL011_REQUIREMENT_ID = "POL-011"


class EmergencyDenyError(ValueError):
    """Raised when emergency deny evaluation fails (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = POL011_REQUIREMENT_ID


class EmergencyDenyScope(str, Enum):
    """Scope for emergency deny rules — independent of provider/model routing."""

    GLOBAL = "global"
    TENANT = "tenant"
    WORKLOAD = "workload"
    ACTION = "action"


@dataclass(frozen=True)
class EmergencyDenyRule:
    """One emergency deny rule distributed outside model/provider paths."""

    rule_id: str
    scope: EmergencyDenyScope
    match_key: str
    reason: str
    requirement_id: str = POL011_REQUIREMENT_ID


@dataclass
class EmergencyDenyRegistry:
    """POL-011: emergency deny rules evaluated before model/provider routing."""

    rules: list[EmergencyDenyRule] = field(default_factory=list)
    audit: list[str] = field(default_factory=list)
    requirement_id: str = POL011_REQUIREMENT_ID


def register_emergency_deny(
    registry: EmergencyDenyRegistry,
    *,
    rule_id: str,
    scope: EmergencyDenyScope | str,
    match_key: str,
    reason: str,
) -> EmergencyDenyRule:
    """Register an emergency deny rule independent of model/provider path."""
    if not rule_id.strip():
        raise EmergencyDenyError("rule_id is required", reason="missing_rule_id")
    if not match_key.strip():
        raise EmergencyDenyError("match_key is required", reason="missing_match_key")
    if not reason.strip():
        raise EmergencyDenyError("reason is required", reason="missing_reason")
    scope_val = scope if isinstance(scope, EmergencyDenyScope) else EmergencyDenyScope(
        str(scope).strip().lower()
    )
    rule = EmergencyDenyRule(
        rule_id=rule_id.strip(),
        scope=scope_val,
        match_key=match_key.strip(),
        reason=reason.strip(),
    )
    registry.rules.append(rule)
    registry.audit.append(f"pol011_registered:{rule.rule_id}:{rule.scope.value}")
    return rule


def evaluate_emergency_deny(
    registry: EmergencyDenyRegistry | None,
    *,
    tenant: str = "",
    workload_identity: str = "",
    action: str = "",
    provider: str = "",
    model: str = "",
) -> dict[str, Any] | None:
    """POL-011: evaluate emergency deny before model/provider path.

    Emergency rules are keyed by tenant/workload/action — NOT by provider/model.
    Returns a deny payload when matched, else None.
    """
    if registry is None or not registry.rules:
        return None
    tenant_norm = tenant.strip()
    workload_norm = workload_identity.strip()
    action_norm = action.strip().lower()
    for rule in registry.rules:
        matched = False
        if rule.scope is EmergencyDenyScope.GLOBAL:
            matched = True
        elif rule.scope is EmergencyDenyScope.TENANT:
            matched = tenant_norm == rule.match_key
        elif rule.scope is EmergencyDenyScope.WORKLOAD:
            matched = workload_norm == rule.match_key
        elif rule.scope is EmergencyDenyScope.ACTION:
            matched = action_norm == rule.match_key.strip().lower()
        if matched:
            return {
                "requirement_id": POL011_REQUIREMENT_ID,
                "denied": True,
                "rule_id": rule.rule_id,
                "scope": rule.scope.value,
                "reason": rule.reason,
                "independent_of_provider": True,
                "provider_ignored": provider,
                "model_ignored": model,
            }
    return None


def require_no_emergency_deny(
    registry: EmergencyDenyRegistry | None,
    *,
    tenant: str = "",
    workload_identity: str = "",
    action: str = "",
    provider: str = "",
    model: str = "",
) -> dict[str, Any]:
    """POL-011: fail closed when an emergency deny rule matches."""
    deny = evaluate_emergency_deny(
        registry,
        tenant=tenant,
        workload_identity=workload_identity,
        action=action,
        provider=provider,
        model=model,
    )
    if deny is not None:
        raise EmergencyDenyError(
            f"POL-011 emergency deny rule {deny['rule_id']!r}: {deny['reason']}",
            reason="emergency_deny",
        )
    return {
        "requirement_id": POL011_REQUIREMENT_ID,
        "denied": False,
        "rules_evaluated": len(registry.rules) if registry else 0,
    }


def refuse_provider_path_bypass(
    *,
    emergency_registry: EmergencyDenyRegistry | None,
    provider_override: str | None,
    context: Mapping[str, Any],
) -> None:
    """POL-011: provider/model override cannot bypass emergency deny registry."""
    if provider_override and emergency_registry is not None:
        deny = evaluate_emergency_deny(
            emergency_registry,
            tenant=str(context.get("tenant", "")),
            workload_identity=str(context.get("workload_identity", "")),
            action=str(context.get("action", "")),
            provider=provider_override,
            model=str(context.get("model", "")),
        )
        if deny is not None:
            raise EmergencyDenyError(
                "POL-011 emergency deny applies regardless of provider override",
                reason="provider_bypass_refused",
            )
