"""Fail-closed isolation / sandbox policy stubs (ISO-001/004/005/010/011).

These are deep policy stubs with enforcement hooks — not real microVM
implementations. Callers MUST treat denials as hard refusals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.runtime.isolation import IsolationTier, TaskRiskProfile

ISO001_REQUIREMENT_ID = "ISO-001"
ISO004_REQUIREMENT_ID = "ISO-004"
ISO005_REQUIREMENT_ID = "ISO-005"
ISO010_REQUIREMENT_ID = "ISO-010"
ISO011_REQUIREMENT_ID = "ISO-011"


class IsolationPolicyError(ValueError):
    """Raised when isolation/sandbox policy invariants fail (fail closed)."""

    def __init__(self, message: str, *, requirement_id: str, reason: str) -> None:
        super().__init__(message)
        self.requirement_id = requirement_id
        self.reason = reason


class ExecutionPlane(str, Enum):
    """Where untrusted work would execute."""

    CONTROL_PLANE_HOST = "control_plane_host"
    SANDBOX = "sandbox"
    UNKNOWN = "unknown"


_DENIED_HOST_EXPOSURES: frozenset[str] = frozenset(
    {
        "host_mount",
        "container_socket",
        "docker_socket",
        "device",
        "metadata_service",
        "control_plane_credential",
        "sibling_workload",
        "host_pid_namespace",
        "host_network",
    }
)


@dataclass(frozen=True)
class SandboxImageDeclaration:
    """Immutable signed base image + disposable writable state (ISO-004)."""

    image_digest: str
    signature_present: bool
    writable_layer_disposable: bool
    base_immutable: bool = True
    requirement_id: str = ISO004_REQUIREMENT_ID


@dataclass(frozen=True)
class ResourceLimitEnvelope:
    """Declared resource limits covering ISO-010 dimensions."""

    cpu_cores: float
    memory_mb: int
    storage_mb: int
    max_processes: int
    wall_time_seconds: float
    network_egress_bytes: int
    provider_spend_units: float
    max_tool_calls: int
    requirement_id: str = ISO010_REQUIREMENT_ID

    def missing_dimensions(self) -> tuple[str, ...]:
        missing: list[str] = []
        checks: tuple[tuple[str, float | int], ...] = (
            ("cpu_cores", self.cpu_cores),
            ("memory_mb", self.memory_mb),
            ("storage_mb", self.storage_mb),
            ("max_processes", self.max_processes),
            ("wall_time_seconds", self.wall_time_seconds),
            ("network_egress_bytes", self.network_egress_bytes),
            ("provider_spend_units", self.provider_spend_units),
            ("max_tool_calls", self.max_tool_calls),
        )
        for name, value in checks:
            if value is None or float(value) <= 0:
                missing.append(name)
        return tuple(missing)


@dataclass
class SandboxCapabilityLease:
    """Ephemeral credentials / network caps revoked on termination (ISO-011)."""

    lease_id: str
    credentials_active: bool = True
    network_capabilities_active: bool = True
    revoked: bool = False
    revoke_audit: list[str] = field(default_factory=list)


def refuse_control_plane_host_execution(
    *,
    plane: ExecutionPlane | str,
    risk_profile: TaskRiskProfile | str,
    isolation_tier: IsolationTier | str | None = None,
) -> None:
    """ISO-001: untrusted agent work MUST NOT execute on the control-plane host."""
    plane_norm = plane if isinstance(plane, ExecutionPlane) else ExecutionPlane(str(plane).strip().lower())
    risk = (
        risk_profile
        if isinstance(risk_profile, TaskRiskProfile)
        else TaskRiskProfile(str(risk_profile).strip().lower())
    )
    untrusted = risk in {
        TaskRiskProfile.UNTRUSTED,
        TaskRiskProfile.HIGH_RISK,
        TaskRiskProfile.HOSTILE,
    }
    if plane_norm is ExecutionPlane.CONTROL_PLANE_HOST and untrusted:
        raise IsolationPolicyError(
            "ISO-001 refuses untrusted agent work on the control-plane host",
            requirement_id=ISO001_REQUIREMENT_ID,
            reason="control_plane_host_execution",
        )
    if plane_norm is ExecutionPlane.UNKNOWN and untrusted:
        raise IsolationPolicyError(
            "ISO-001 refuses untrusted work with unknown execution plane (fail closed)",
            requirement_id=ISO001_REQUIREMENT_ID,
            reason="unknown_execution_plane",
        )
    if isolation_tier is IsolationTier.PROCESS and risk in {
        TaskRiskProfile.HIGH_RISK,
        TaskRiskProfile.HOSTILE,
    }:
        raise IsolationPolicyError(
            "ISO-001/003: high-risk/hostile work cannot use process-tier host adjacency",
            requirement_id=ISO001_REQUIREMENT_ID,
            reason="process_tier_host_adjacent",
        )


def require_signed_immutable_sandbox_image(declaration: SandboxImageDeclaration) -> None:
    """ISO-004: sandboxes MUST start from immutable, signed images + disposable state."""
    if not declaration.image_digest.strip():
        raise IsolationPolicyError(
            "ISO-004 requires a non-empty image_digest",
            requirement_id=ISO004_REQUIREMENT_ID,
            reason="missing_image_digest",
        )
    if not declaration.signature_present:
        raise IsolationPolicyError(
            "ISO-004 refuses unsigned sandbox base images",
            requirement_id=ISO004_REQUIREMENT_ID,
            reason="unsigned_base_image",
        )
    if not declaration.base_immutable:
        raise IsolationPolicyError(
            "ISO-004 refuses mutable sandbox base images",
            requirement_id=ISO004_REQUIREMENT_ID,
            reason="mutable_base_image",
        )
    if not declaration.writable_layer_disposable:
        raise IsolationPolicyError(
            "ISO-004 refuses non-disposable writable sandbox state",
            requirement_id=ISO004_REQUIREMENT_ID,
            reason="persistent_writable_state",
        )


def refuse_default_host_exposures(
    requested_exposures: Sequence[str] | Mapping[str, bool],
) -> None:
    """ISO-005: host mounts/sockets/devices/metadata/creds/siblings denied by default."""
    if isinstance(requested_exposures, Mapping):
        names = [k for k, enabled in requested_exposures.items() if enabled]
    else:
        names = [str(x).strip().lower() for x in requested_exposures if str(x).strip()]
    denied = sorted({n for n in names if n in _DENIED_HOST_EXPOSURES})
    if denied:
        raise IsolationPolicyError(
            f"ISO-005 denies host exposures by default: {denied}",
            requirement_id=ISO005_REQUIREMENT_ID,
            reason="host_exposure_denied",
        )


def require_resource_limit_envelope(limits: ResourceLimitEnvelope | None) -> ResourceLimitEnvelope:
    """ISO-010: resource limits MUST cover CPU/memory/storage/procs/time/net/spend/tools."""
    if limits is None:
        raise IsolationPolicyError(
            "ISO-010 requires a ResourceLimitEnvelope before sandbox start",
            requirement_id=ISO010_REQUIREMENT_ID,
            reason="missing_resource_limits",
        )
    missing = limits.missing_dimensions()
    if missing:
        raise IsolationPolicyError(
            f"ISO-010 resource limits missing or non-positive: {list(missing)}",
            requirement_id=ISO010_REQUIREMENT_ID,
            reason="incomplete_resource_limits",
        )
    return limits


def revoke_sandbox_capabilities_on_termination(
    lease: SandboxCapabilityLease,
    *,
    guest_cleanup_succeeded: bool = False,
) -> SandboxCapabilityLease:
    """ISO-011: terminate MUST revoke credentials and network even if guest cleanup fails."""
    audit = list(lease.revoke_audit)
    if not guest_cleanup_succeeded:
        audit.append("guest_cleanup_failed_or_skipped")
    audit.append("credentials_revoked")
    audit.append("network_capabilities_revoked")
    lease.credentials_active = False
    lease.network_capabilities_active = False
    lease.revoked = True
    lease.revoke_audit = audit
    return lease


def assert_sandbox_start_policy(
    *,
    plane: ExecutionPlane | str,
    risk_profile: TaskRiskProfile | str,
    isolation_tier: IsolationTier | str | None,
    image: SandboxImageDeclaration | None,
    host_exposures: Sequence[str] | Mapping[str, bool] = (),
    resource_limits: ResourceLimitEnvelope | None,
) -> dict[str, Any]:
    """Composite fail-closed gate used by ContinuumTrialHarness start paths."""
    refuse_control_plane_host_execution(
        plane=plane,
        risk_profile=risk_profile,
        isolation_tier=isolation_tier,
    )
    if image is None:
        raise IsolationPolicyError(
            "ISO-004 requires SandboxImageDeclaration at sandbox start",
            requirement_id=ISO004_REQUIREMENT_ID,
            reason="missing_image_declaration",
        )
    require_signed_immutable_sandbox_image(image)
    refuse_default_host_exposures(host_exposures)
    limits = require_resource_limit_envelope(resource_limits)
    return {
        "execution_plane": plane if isinstance(plane, str) else plane.value,
        "image_digest": image.image_digest,
        "resource_limits_ok": True,
        "host_exposures_denied_default": True,
        "requirement_ids": [
            ISO001_REQUIREMENT_ID,
            ISO004_REQUIREMENT_ID,
            ISO005_REQUIREMENT_ID,
            ISO010_REQUIREMENT_ID,
        ],
        "limits": {
            "cpu_cores": limits.cpu_cores,
            "memory_mb": limits.memory_mb,
            "storage_mb": limits.storage_mb,
            "max_processes": limits.max_processes,
            "wall_time_seconds": limits.wall_time_seconds,
            "network_egress_bytes": limits.network_egress_bytes,
            "provider_spend_units": limits.provider_spend_units,
            "max_tool_calls": limits.max_tool_calls,
        },
    }
