"""Fork snapshot credential/handle policy (ISO-013).

Sandbox snapshots used for forks MUST exclude or rotate credentials and
nondeterministic external handles before reuse.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Sequence

ISO013_REQUIREMENT_ID = "ISO-013"


class SnapshotCredentialPolicy(str, Enum):
    """How credentials are handled in fork snapshots."""

    EXCLUDED = "excluded"
    ROTATED = "rotated"
    PRESENT_UNCHANGED = "present_unchanged"


class SnapshotHandlePolicy(str, Enum):
    """How nondeterministic external handles are handled."""

    EXCLUDED = "excluded"
    ROTATED = "rotated"
    PRESENT_UNCHANGED = "present_unchanged"


class SnapshotPolicyError(ValueError):
    """Raised when fork snapshot policy invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = ISO013_REQUIREMENT_ID


@dataclass(frozen=True)
class ForkSnapshotDeclaration:
    """Declared fork snapshot state after credential/handle sanitization."""

    snapshot_id: str
    base_snapshot_id: str
    credential_policy: SnapshotCredentialPolicy
    handle_policy: SnapshotHandlePolicy
    credential_ids_excluded: tuple[str, ...] = field(default_factory=tuple)
    handles_rotated: tuple[str, ...] = field(default_factory=tuple)
    requirement_id: str = ISO013_REQUIREMENT_ID


def prepare_fork_snapshot(
    *,
    snapshot_id: str,
    base_snapshot_id: str,
    active_credential_ids: Sequence[str] = (),
    active_external_handles: Sequence[str] = (),
    credential_policy: SnapshotCredentialPolicy | None = None,
    handle_policy: SnapshotHandlePolicy | None = None,
) -> ForkSnapshotDeclaration:
    """ISO-013: prepare fork snapshot with credentials excluded or rotated."""
    if not snapshot_id.strip():
        raise SnapshotPolicyError("snapshot_id is required", reason="missing_snapshot_id")
    if not base_snapshot_id.strip():
        raise SnapshotPolicyError(
            "base_snapshot_id is required", reason="missing_base_snapshot_id"
        )

    creds = tuple(str(c).strip() for c in active_credential_ids if str(c).strip())
    handles = tuple(str(h).strip() for h in active_external_handles if str(h).strip())

    resolved_cred_policy = credential_policy
    if resolved_cred_policy is None:
        resolved_cred_policy = (
            SnapshotCredentialPolicy.EXCLUDED
            if creds
            else SnapshotCredentialPolicy.EXCLUDED
        )
    resolved_handle_policy = handle_policy
    if resolved_handle_policy is None:
        resolved_handle_policy = (
            SnapshotHandlePolicy.ROTATED
            if handles
            else SnapshotHandlePolicy.EXCLUDED
        )

    if creds and resolved_cred_policy is SnapshotCredentialPolicy.PRESENT_UNCHANGED:
        raise SnapshotPolicyError(
            "ISO-013 refuses fork snapshots with unchanged active credentials",
            reason="credentials_not_excluded_or_rotated",
        )
    if handles and resolved_handle_policy is SnapshotHandlePolicy.PRESENT_UNCHANGED:
        raise SnapshotPolicyError(
            "ISO-013 refuses fork snapshots with unchanged nondeterministic handles",
            reason="handles_not_excluded_or_rotated",
        )

    excluded_creds = creds if resolved_cred_policy is SnapshotCredentialPolicy.EXCLUDED else ()
    rotated_handles = handles if resolved_handle_policy is SnapshotHandlePolicy.ROTATED else ()

    return ForkSnapshotDeclaration(
        snapshot_id=snapshot_id.strip(),
        base_snapshot_id=base_snapshot_id.strip(),
        credential_policy=resolved_cred_policy,
        handle_policy=resolved_handle_policy,
        credential_ids_excluded=excluded_creds,
        handles_rotated=rotated_handles,
    )


def fork_snapshot_payload(declaration: ForkSnapshotDeclaration) -> dict[str, Any]:
    """Serialize fork snapshot declaration for evidence."""
    return {
        "snapshot_id": declaration.snapshot_id,
        "base_snapshot_id": declaration.base_snapshot_id,
        "credential_policy": declaration.credential_policy.value,
        "handle_policy": declaration.handle_policy.value,
        "credential_ids_excluded": list(declaration.credential_ids_excluded),
        "handles_rotated": list(declaration.handles_rotated),
        "requirement_id": declaration.requirement_id,
    }
