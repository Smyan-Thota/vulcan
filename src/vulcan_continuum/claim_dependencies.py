"""Claim dependency change invalidation (CLM-005)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping

from vulcan_continuum.claims import Claim, ClaimRegistry, ClaimStatus

CLM005_REQUIREMENT_ID = "CLM-005"

MATERIAL_DEPENDENCY_KEYS: frozenset[str] = frozenset(
    {
        "model",
        "provider",
        "adapter",
        "benchmark",
        "oracle",
        "sandbox",
        "policy",
        "analysis_plan",
        "population",
        "environment",
    }
)


class ClaimDependencyError(ValueError):
    """Raised when material claim dependency changes are mishandled (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = CLM005_REQUIREMENT_ID


class DependencyChangeDisposition(str, Enum):
    """Allowed post-change claim dispositions under CLM-005."""

    REVOKED = "revoked"
    REQUALIFICATION_REQUIRED = "requalification_required"


@dataclass(frozen=True)
class DependencySnapshot:
    """Declared claim dependencies at a point in time."""

    claim_id: str
    claim_version: str
    dependencies: dict[str, str]
    requirement_id: str = CLM005_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.claim_id.strip() or not self.claim_version.strip():
            raise ClaimDependencyError(
                "CLM-005 claim_id and claim_version are required",
                reason="missing_claim_identity",
            )
        if not self.dependencies:
            raise ClaimDependencyError(
                "CLM-005 dependencies must be non-empty",
                reason="empty_dependencies",
            )


def material_dependency_diff(
    before: Mapping[str, str],
    after: Mapping[str, str],
) -> dict[str, tuple[str | None, str | None]]:
    """Return material dependency keys that changed between snapshots."""
    keys = set(before) | set(after)
    changed: dict[str, tuple[str | None, str | None]] = {}
    for key in keys:
        if key not in MATERIAL_DEPENDENCY_KEYS and key not in before and key not in after:
            continue
        if key not in MATERIAL_DEPENDENCY_KEYS:
            # Non-material extras still tracked if both present and differ? Skip.
            continue
        old = before.get(key)
        new = after.get(key)
        if old != new:
            changed[key] = (old, new)
    return changed


def refuse_active_claim_after_material_dependency_change(
    *,
    claim: Claim | Mapping[str, Any],
    before: Mapping[str, str],
    after: Mapping[str, str],
) -> None:
    """CLM-005: material dependency change invalidates active display under the claim."""
    changed = material_dependency_diff(before, after)
    if not changed:
        return
    if isinstance(claim, Claim):
        status = claim.status
        claim_id = claim.claim_id
    else:
        status_raw = claim.get("status", ClaimStatus.ACTIVE)
        status = (
            status_raw
            if isinstance(status_raw, ClaimStatus)
            else ClaimStatus(str(status_raw))
        )
        claim_id = str(claim.get("claim_id", ""))
    if status is ClaimStatus.ACTIVE:
        raise ClaimDependencyError(
            f"CLM-005 material dependency change on claim {claim_id!r} requires "
            "status revoked or requalification_required before new results "
            f"(changed: {', '.join(sorted(changed))})",
            reason="active_after_material_change",
        )


def apply_material_dependency_change(
    registry: ClaimRegistry,
    *,
    claim_id: str,
    version: str,
    before: Mapping[str, str],
    after: Mapping[str, str],
    disposition: DependencyChangeDisposition | str,
) -> Claim:
    """CLM-005: move claim to revoked/requalification_required on material change.

    Returns the updated claim. Fails closed if there is no material change but
    disposition is requested incorrectly, or if disposition is invalid.
    """
    claim = registry.get(claim_id, version)
    if claim is None:
        raise ClaimDependencyError(
            f"CLM-005 claim not found: {claim_id}@{version}",
            reason="claim_not_found",
        )
    changed = material_dependency_diff(before, after)
    if not changed:
        raise ClaimDependencyError(
            "CLM-005 no material dependency change detected",
            reason="no_material_change",
        )
    if isinstance(disposition, DependencyChangeDisposition):
        disp = disposition
    else:
        try:
            disp = DependencyChangeDisposition(str(disposition).strip().lower())
        except ValueError as exc:
            raise ClaimDependencyError(
                f"CLM-005 disposition must be revoked or requalification_required, "
                f"got {disposition!r}",
                reason="invalid_disposition",
            ) from exc
    new_status = (
        ClaimStatus.REVOKED
        if disp is DependencyChangeDisposition.REVOKED
        else ClaimStatus.REQUALIFICATION_REQUIRED
    )
    return registry.update_status(claim_id, version, new_status)


def refuse_new_results_under_stale_claim(
    *,
    claim: Claim | Mapping[str, Any],
    displaying_new_results: bool,
) -> None:
    """CLM-005: refuse displaying new results under revoked/requalification claims."""
    if not displaying_new_results:
        return
    if isinstance(claim, Claim):
        status = claim.status
        claim_id = claim.claim_id
    else:
        status_raw = claim.get("status", ClaimStatus.DRAFT)
        status = (
            status_raw
            if isinstance(status_raw, ClaimStatus)
            else ClaimStatus(str(status_raw))
        )
        claim_id = str(claim.get("claim_id", ""))
    if status in (ClaimStatus.REVOKED, ClaimStatus.REQUALIFICATION_REQUIRED):
        raise ClaimDependencyError(
            f"CLM-005 refuses new results under claim {claim_id!r} with status "
            f"{status.value}",
            reason="new_results_under_invalid_claim",
        )


def require_dependency_change_handled(
    *,
    claim: Claim | Mapping[str, Any],
    before: Mapping[str, str],
    after: Mapping[str, str],
) -> dict[str, Any]:
    """CLM-005: validate material changes moved claim off active before new results."""
    changed = material_dependency_diff(before, after)
    if changed:
        refuse_active_claim_after_material_dependency_change(
            claim=claim,
            before=before,
            after=after,
        )
    if isinstance(claim, Claim):
        status = claim.status.value
        claim_id = claim.claim_id
        version = claim.version
    else:
        status = str(claim.get("status", ""))
        claim_id = str(claim.get("claim_id", ""))
        version = str(claim.get("version", ""))
    return {
        "requirement_id": CLM005_REQUIREMENT_ID,
        "claim_id": claim_id,
        "claim_version": version,
        "material_changes": sorted(changed),
        "status": status,
        "qualified": False,
    }
