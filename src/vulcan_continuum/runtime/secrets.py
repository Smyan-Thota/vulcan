"""Short-lived scoped secret leases (ISO-009).

Secrets MUST be short-lived, scoped, auditable, non-exportable where possible,
and absent from model-visible context unless explicitly necessary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

ISO009_REQUIREMENT_ID = "ISO-009"


class SecretExportPolicy(str, Enum):
    """Whether a secret may appear in model-visible context."""

    DENY = "deny"
    EXPLICITLY_AUTHORIZED = "explicitly_authorized"


class SecretLeaseError(ValueError):
    """Raised when secret lease invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = ISO009_REQUIREMENT_ID


@dataclass
class SecretLease:
    """Short-lived, scoped, auditable secret lease (ISO-009)."""

    lease_id: str
    scope: str
    issued_at: datetime
    expires_at: datetime
    export_policy: SecretExportPolicy = SecretExportPolicy.DENY
    export_authorization_id: str | None = None
    revoked: bool = False
    audit: list[str] = field(default_factory=list)
    requirement_id: str = ISO009_REQUIREMENT_ID

    @property
    def is_valid(self) -> bool:
        now = datetime.now(timezone.utc)
        if self.revoked:
            return False
        return self.issued_at <= now < self.expires_at


def issue_short_lived_secret(
    *,
    lease_id: str,
    scope: str,
    ttl_seconds: float,
    export_policy: SecretExportPolicy = SecretExportPolicy.DENY,
    export_authorization_id: str | None = None,
) -> SecretLease:
    """Issue a short-lived scoped secret lease; fail closed on invalid params."""
    if not lease_id.strip():
        raise SecretLeaseError("lease_id is required", reason="missing_lease_id")
    if not scope.strip():
        raise SecretLeaseError("scope is required", reason="missing_scope")
    if ttl_seconds <= 0:
        raise SecretLeaseError(
            "ISO-009 requires positive ttl_seconds for short-lived secrets",
            reason="invalid_ttl",
        )
    if export_policy is SecretExportPolicy.EXPLICITLY_AUTHORIZED:
        if not (export_authorization_id or "").strip():
            raise SecretLeaseError(
                "ISO-009 export to model context requires explicit authorization_id",
                reason="missing_export_authorization",
            )
    now = datetime.now(timezone.utc)
    return SecretLease(
        lease_id=lease_id.strip(),
        scope=scope.strip(),
        issued_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
        export_policy=export_policy,
        export_authorization_id=export_authorization_id,
        audit=["iso009_lease_issued"],
    )


def require_valid_secret_lease(lease: SecretLease | None) -> SecretLease:
    """Fail closed when secret lease is missing, expired, or revoked."""
    if lease is None:
        raise SecretLeaseError(
            "ISO-009 requires an active secret lease",
            reason="missing_lease",
        )
    if lease.revoked:
        raise SecretLeaseError(
            f"ISO-009 secret lease {lease.lease_id!r} is revoked",
            reason="lease_revoked",
        )
    if not lease.is_valid:
        raise SecretLeaseError(
            f"ISO-009 secret lease {lease.lease_id!r} expired or not yet valid",
            reason="lease_expired",
        )
    return lease


def revoke_secret_lease(lease: SecretLease, *, reason: str = "sandbox_termination") -> SecretLease:
    """Revoke a secret lease; audit trail preserved."""
    audit = list(lease.audit)
    audit.append(f"iso009_revoked:{reason}")
    lease.revoked = True
    lease.audit = audit
    return lease


def refuse_secret_in_model_context(
    *,
    secret_value: str,
    model_visible_material: str | Mapping[str, Any] | Sequence[Any],
    lease: SecretLease | None = None,
) -> None:
    """ISO-009: secrets MUST NOT appear in model-visible context without authorization."""
    if not secret_value.strip():
        return
    blob = _material_to_text(model_visible_material)
    if secret_value not in blob:
        return
    if lease is not None and lease.export_policy is SecretExportPolicy.EXPLICITLY_AUTHORIZED:
        if lease.is_valid and not lease.revoked:
            return
    raise SecretLeaseError(
        "ISO-009 refuses secret material in model-visible context",
        reason="secret_leaked_to_model_context",
    )


def secret_lease_payload(lease: SecretLease) -> dict[str, Any]:
    """Serialize lease metadata without exporting secret material."""
    return {
        "lease_id": lease.lease_id,
        "scope": lease.scope,
        "issued_at": lease.issued_at.isoformat(),
        "expires_at": lease.expires_at.isoformat(),
        "export_policy": lease.export_policy.value,
        "revoked": lease.revoked,
        "valid": lease.is_valid,
        "audit": list(lease.audit),
        "requirement_id": lease.requirement_id,
    }


def _material_to_text(material: str | Mapping[str, Any] | Sequence[Any]) -> str:
    if isinstance(material, str):
        return material
    if isinstance(material, Mapping):
        parts = [str(k) + str(v) for k, v in material.items()]
        return " ".join(parts)
    return " ".join(str(x) for x in material)
