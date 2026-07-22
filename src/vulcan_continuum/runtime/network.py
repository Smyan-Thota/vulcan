"""Default-deny network egress mediator stub (ISO-008)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime.capability_broker import (
    POLICY_VERSION,
    ActorRole,
    PolicyDecision,
    PolicyReceipt,
)
from vulcan_continuum.runtime.isolation import IsolationTier


@dataclass(frozen=True)
class NetworkDestination:
    """Allowlisted egress destination identity."""

    host: str
    protocol: str = "https"
    purpose: str = "provider"


@dataclass
class NetworkDefaultDeny:
    """Mediate egress: allowlist destinations only; deny by default (ISO-008)."""

    policy_version: str = POLICY_VERSION
    _allowlist: set[tuple[str, str]] = field(default_factory=set)

    def allow_destination(self, *, host: str, protocol: str = "https") -> None:
        """Register an explicit destination allowlist entry."""
        normalized_host = host.strip().lower()
        normalized_protocol = protocol.strip().lower()
        if not normalized_host:
            raise ValueError("host is required")
        if not normalized_protocol:
            raise ValueError("protocol is required")
        self._allowlist.add((normalized_host, normalized_protocol))

    def evaluate_egress(
        self,
        *,
        actor: str,
        actor_role: ActorRole,
        destination: NetworkDestination,
        run_kind: RunKind,
        sandbox_tier: IsolationTier | str,
        identity: str = "workload",
    ) -> PolicyReceipt:
        """Emit a PolicyReceipt-compatible egress decision; unknown hosts are denied."""
        host = destination.host.strip().lower()
        protocol = destination.protocol.strip().lower()
        tier = (
            sandbox_tier.value
            if isinstance(sandbox_tier, IsolationTier)
            else str(sandbox_tier)
        )
        resource = f"net://{protocol}/{host}"
        action = "network_egress"
        request_payload: dict[str, Any] = {
            "actor": actor,
            "actor_role": actor_role.value,
            "action": action,
            "resource": resource,
            "run_kind": run_kind.value,
            "sandbox_tier": tier,
            "identity": identity,
            "purpose": destination.purpose,
        }
        input_digest = _canonical_digest(request_payload)

        if not host or not protocol:
            return PolicyReceipt(
                policy_version=self.policy_version,
                input_digest=input_digest,
                actor=actor,
                actor_role=actor_role,
                action=action,
                resource=resource,
                run_kind=run_kind,
                sandbox_tier=tier,
                decision=PolicyDecision.DENY,
                obligations=("default_deny", "invalid_destination"),
                enforcement_result="denied",
                notes=("missing host or protocol",),
            )

        if (host, protocol) not in self._allowlist:
            return PolicyReceipt(
                policy_version=self.policy_version,
                input_digest=input_digest,
                actor=actor,
                actor_role=actor_role,
                action=action,
                resource=resource,
                run_kind=run_kind,
                sandbox_tier=tier,
                decision=PolicyDecision.DENY,
                obligations=("default_deny", "unknown_host"),
                enforcement_result="denied",
                notes=("ISO-008: egress denied for non-allowlisted destination",),
            )

        return PolicyReceipt(
            policy_version=self.policy_version,
            input_digest=input_digest,
            actor=actor,
            actor_role=actor_role,
            action=action,
            resource=resource,
            run_kind=run_kind,
            sandbox_tier=tier,
            decision=PolicyDecision.ALLOW,
            obligations=("mediated_egress",),
            enforcement_result="allowed",
            notes=("destination allowlisted",),
        )


def _canonical_digest(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
