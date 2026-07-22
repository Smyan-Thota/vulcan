"""Filesystem scope enforcement at the operating boundary (ISO-006).

Filesystem scope MUST be enforced by the sandbox operating boundary — not by
string path allowlists alone. These stubs fail closed when enforcement would
rely solely on string matching without boundary observation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from vulcan_continuum.evidence.sandbox_effects import (
    SandboxBoundaryObserver,
    SideEffectCategory,
)

ISO006_REQUIREMENT_ID = "ISO-006"


class FilesystemEnforcementMode(str, Enum):
    """How filesystem scope is enforced."""

    BOUNDARY_OBSERVED = "boundary_observed"
    STRING_ALLOWLIST_ONLY = "string_allowlist_only"
    UNCONFIGURED = "unconfigured"


class FilesystemScopeError(ValueError):
    """Raised when filesystem scope policy invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = ISO006_REQUIREMENT_ID


@dataclass
class FilesystemScopePolicy:
    """Declared filesystem scope enforcement for a sandbox (ISO-006)."""

    sandbox_id: str
    enforcement_mode: FilesystemEnforcementMode = FilesystemEnforcementMode.UNCONFIGURED
    boundary_observer_attached: bool = False
    string_allowlist_paths: tuple[str, ...] = field(default_factory=tuple)
    audit: list[str] = field(default_factory=list)


def refuse_string_allowlist_only_filesystem(
    *,
    enforcement_mode: FilesystemEnforcementMode | str,
    boundary_observer_attached: bool = False,
) -> None:
    """ISO-006: refuse filesystem scope enforced only via string allowlists."""
    mode = (
        enforcement_mode
        if isinstance(enforcement_mode, FilesystemEnforcementMode)
        else FilesystemEnforcementMode(str(enforcement_mode).strip().lower())
    )
    if mode is FilesystemEnforcementMode.STRING_ALLOWLIST_ONLY:
        raise FilesystemScopeError(
            "ISO-006 refuses string-allowlist-only filesystem scope; "
            "operating boundary enforcement required",
            reason="string_allowlist_only",
        )
    if mode is FilesystemEnforcementMode.UNCONFIGURED:
        raise FilesystemScopeError(
            "ISO-006 refuses unconfigured filesystem scope (fail closed)",
            reason="unconfigured_filesystem_scope",
        )
    if not boundary_observer_attached:
        raise FilesystemScopeError(
            "ISO-006 requires sandbox boundary observer for filesystem scope",
            reason="missing_boundary_observer",
        )


def assert_boundary_filesystem_scope(
    observer: SandboxBoundaryObserver,
    *,
    path: str,
    operation: str = "access",
) -> dict[str, Any]:
    """Record filesystem access at the sandbox boundary (not string allowlist alone)."""
    if not path.strip():
        raise FilesystemScopeError(
            "ISO-006 requires non-empty path for boundary filesystem check",
            reason="empty_path",
        )
    observation = observer.observe_boundary(
        category=SideEffectCategory.FILESYSTEM,
        effect_id=f"fs:{operation}:{path}",
        summary=f"filesystem {operation} at boundary",
        details={"path": path, "operation": operation, "enforcement": "boundary"},
    )
    return {
        "requirement_id": ISO006_REQUIREMENT_ID,
        "enforcement_mode": FilesystemEnforcementMode.BOUNDARY_OBSERVED.value,
        "path": path,
        "operation": operation,
        "observation_id": observation.effect_id,
        "boundary_observed": observation.is_boundary_observation,
    }


def configure_filesystem_scope_policy(
    *,
    sandbox_id: str,
    boundary_observer: SandboxBoundaryObserver | None,
    string_allowlist_paths: tuple[str, ...] = (),
) -> FilesystemScopePolicy:
    """Configure filesystem scope; fail closed unless boundary enforcement is active."""
    has_boundary = boundary_observer is not None
    if string_allowlist_paths and not has_boundary:
        refuse_string_allowlist_only_filesystem(
            enforcement_mode=FilesystemEnforcementMode.STRING_ALLOWLIST_ONLY,
            boundary_observer_attached=False,
        )
    mode = (
        FilesystemEnforcementMode.BOUNDARY_OBSERVED
        if has_boundary
        else FilesystemEnforcementMode.UNCONFIGURED
    )
    refuse_string_allowlist_only_filesystem(
        enforcement_mode=mode,
        boundary_observer_attached=has_boundary,
    )
    audit = ["iso006_boundary_filesystem_scope_configured"]
    if string_allowlist_paths:
        audit.append(
            "iso006_string_paths_supplementary_only:"
            + ",".join(string_allowlist_paths)
        )
    return FilesystemScopePolicy(
        sandbox_id=sandbox_id,
        enforcement_mode=mode,
        boundary_observer_attached=has_boundary,
        string_allowlist_paths=string_allowlist_paths,
        audit=audit,
    )
