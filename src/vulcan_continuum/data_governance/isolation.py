"""Data-domain isolation, access grants, and retention (DAT-004/005/006/008)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.data_governance.collection import DataGovernanceError

DAT004_REQUIREMENT_ID = "DAT-004"
DAT005_REQUIREMENT_ID = "DAT-005"
DAT006_REQUIREMENT_ID = "DAT-006"
DAT008_REQUIREMENT_ID = "DAT-008"


class DataDomain(str, Enum):
    """DAT-004 isolation domains."""

    TENANT = "tenant"
    BENCHMARK = "benchmark"
    REPAIR_MEMORY = "repair_memory"
    INCIDENT = "incident"


class DataClass(str, Enum):
    """DAT-006 data classes requiring retention/deletion handling."""

    EVIDENCE_BUNDLE = "evidence_bundle"
    RAW_LOG = "raw_log"
    REPAIR_MEMORY = "repair_memory"
    INCIDENT_RECORD = "incident_record"
    DERIVED_METRIC = "derived_metric"
    EXPORT_PACKAGE = "export_package"


@dataclass(frozen=True)
class DomainIdentity:
    """Identity bound to a data domain."""

    domain: DataDomain
    identity_id: str
    requirement_id: str = DAT004_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.identity_id.strip():
            raise DataGovernanceError(
                "DAT-004 identity_id is required",
                reason="missing_identity",
                requirement_id=DAT004_REQUIREMENT_ID,
            )


@dataclass(frozen=True)
class AccessGrant:
    """DAT-005: least-privilege, time-bounded, attributable access."""

    grant_id: str
    actor_id: str
    domain: DataDomain
    resource_id: str
    permissions: tuple[str, ...]
    expires_at: datetime
    reviewed_by: str
    requirement_id: str = DAT005_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.grant_id.strip() or not self.actor_id.strip():
            raise DataGovernanceError(
                "DAT-005 grant_id and actor_id are required",
                reason="missing_attribution",
                requirement_id=DAT005_REQUIREMENT_ID,
            )
        if not self.resource_id.strip():
            raise DataGovernanceError(
                "DAT-005 resource_id is required",
                reason="missing_resource",
                requirement_id=DAT005_REQUIREMENT_ID,
            )
        if not self.permissions:
            raise DataGovernanceError(
                "DAT-005 permissions must be explicit (least privilege)",
                reason="empty_permissions",
                requirement_id=DAT005_REQUIREMENT_ID,
            )
        lowered = {p.lower() for p in self.permissions}
        if "admin" in lowered and len(self.permissions) > 1:
            raise DataGovernanceError(
                "DAT-005 refuses broad admin combined with other permissions",
                reason="privilege_expansion",
                requirement_id=DAT005_REQUIREMENT_ID,
            )
        if not self.reviewed_by.strip():
            raise DataGovernanceError(
                "DAT-005 reviewed_by is required (reviewable access)",
                reason="missing_reviewer",
                requirement_id=DAT005_REQUIREMENT_ID,
            )
        if self.expires_at.tzinfo is None:
            raise DataGovernanceError(
                "DAT-005 expires_at must be timezone-aware",
                reason="naive_timestamp",
                requirement_id=DAT005_REQUIREMENT_ID,
            )


@dataclass(frozen=True)
class RetentionPolicy:
    """DAT-006: retention, deletion, legal hold, export, derived-data handling."""

    data_class: DataClass
    retention_days: int
    deletion_procedure: str
    legal_hold_supported: bool
    export_procedure: str
    derived_data_procedure: str
    requirement_id: str = DAT006_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if self.retention_days < 0:
            raise DataGovernanceError(
                "DAT-006 retention_days must be >= 0",
                reason="invalid_retention",
                requirement_id=DAT006_REQUIREMENT_ID,
            )
        for field_name in (
            "deletion_procedure",
            "export_procedure",
            "derived_data_procedure",
        ):
            if not str(getattr(self, field_name)).strip():
                raise DataGovernanceError(
                    f"DAT-006 {field_name} must be specified",
                    reason="incomplete_retention_policy",
                    requirement_id=DAT006_REQUIREMENT_ID,
                )


@dataclass(frozen=True)
class EvidenceTombstone:
    """DAT-008: non-sensitive tombstone after evidence deletion."""

    bundle_id: str
    deleted_at: datetime
    deletion_reason: str
    prior_manifest_digest: str
    actor_id: str
    sensitive_residual: bool = False
    requirement_id: str = DAT008_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.bundle_id.strip():
            raise DataGovernanceError(
                "DAT-008 bundle_id is required",
                reason="missing_bundle_id",
                requirement_id=DAT008_REQUIREMENT_ID,
            )
        if not self.deletion_reason.strip() or not self.actor_id.strip():
            raise DataGovernanceError(
                "DAT-008 deletion_reason and actor_id are required",
                reason="incomplete_tombstone",
                requirement_id=DAT008_REQUIREMENT_ID,
            )
        if len(self.prior_manifest_digest) != 64:
            raise DataGovernanceError(
                "DAT-008 prior_manifest_digest must be 64-char SHA-256 hex",
                reason="invalid_digest",
                requirement_id=DAT008_REQUIREMENT_ID,
            )
        if self.deleted_at.tzinfo is None:
            raise DataGovernanceError(
                "DAT-008 deleted_at must be timezone-aware",
                reason="naive_timestamp",
                requirement_id=DAT008_REQUIREMENT_ID,
            )
        if self.sensitive_residual:
            raise DataGovernanceError(
                "DAT-008 tombstone must not retain sensitive residual content",
                reason="sensitive_residual",
                requirement_id=DAT008_REQUIREMENT_ID,
            )


@dataclass
class DomainIsolationRegistry:
    """In-memory domain isolation map (DAT-004 stub)."""

    bindings: dict[str, DomainIdentity] = field(default_factory=dict)
    requirement_id: str = DAT004_REQUIREMENT_ID

    def bind(self, resource_id: str, identity: DomainIdentity) -> None:
        if not resource_id.strip():
            raise DataGovernanceError(
                "DAT-004 resource_id is required",
                reason="missing_resource",
                requirement_id=DAT004_REQUIREMENT_ID,
            )
        existing = self.bindings.get(resource_id)
        if existing is not None and (
            existing.domain != identity.domain
            or existing.identity_id != identity.identity_id
        ):
            raise DataGovernanceError(
                f"DAT-004 resource {resource_id!r} already bound to "
                f"{existing.domain.value}/{existing.identity_id}",
                reason="identity_collision",
                requirement_id=DAT004_REQUIREMENT_ID,
            )
        self.bindings[resource_id] = identity


def refuse_cross_domain_access(
    *,
    resource_domain: DataDomain | str,
    actor_domain: DataDomain | str,
    same_identity: bool,
) -> None:
    """DAT-004: refuse cross-domain access without matching identity/policy."""
    res = (
        resource_domain
        if isinstance(resource_domain, DataDomain)
        else DataDomain(str(resource_domain).strip().lower())
    )
    act = (
        actor_domain
        if isinstance(actor_domain, DataDomain)
        else DataDomain(str(actor_domain).strip().lower())
    )
    if res != act or not same_identity:
        raise DataGovernanceError(
            f"DAT-004 refuses cross-domain access "
            f"(resource={res.value}, actor={act.value}, "
            f"same_identity={same_identity})",
            reason="cross_domain_access",
            requirement_id=DAT004_REQUIREMENT_ID,
        )


def require_domain_isolation(
    registry: DomainIsolationRegistry,
    *,
    resource_id: str,
    actor: DomainIdentity,
) -> dict[str, Any]:
    """DAT-004: verify resource is isolated to the actor's domain identity."""
    bound = registry.bindings.get(resource_id)
    if bound is None:
        raise DataGovernanceError(
            f"DAT-004 unknown resource {resource_id!r}",
            reason="unknown_resource",
            requirement_id=DAT004_REQUIREMENT_ID,
        )
    refuse_cross_domain_access(
        resource_domain=bound.domain,
        actor_domain=actor.domain,
        same_identity=bound.identity_id == actor.identity_id,
    )
    return {
        "requirement_id": DAT004_REQUIREMENT_ID,
        "resource_id": resource_id,
        "domain": bound.domain.value,
        "identity_id": bound.identity_id,
        "isolated": True,
        "qualified": False,
    }


def assert_access_grant_valid(
    grant: AccessGrant | Mapping[str, Any],
    *,
    actor_id: str,
    domain: DataDomain | str,
    resource_id: str,
    permission: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """DAT-005: fail closed when access is not least-privilege/time-bounded."""
    parsed = (
        grant
        if isinstance(grant, AccessGrant)
        else AccessGrant(
            grant_id=str(grant.get("grant_id", "")),
            actor_id=str(grant.get("actor_id", "")),
            domain=(
                grant["domain"]
                if isinstance(grant.get("domain"), DataDomain)
                else DataDomain(str(grant.get("domain", "")).strip().lower())
            ),
            resource_id=str(grant.get("resource_id", "")),
            permissions=tuple(str(p) for p in (grant.get("permissions") or ())),
            expires_at=(
                grant["expires_at"]
                if isinstance(grant.get("expires_at"), datetime)
                else datetime.fromisoformat(
                    str(grant.get("expires_at", "")).replace("Z", "+00:00")
                )
            ),
            reviewed_by=str(grant.get("reviewed_by", "")),
        )
    )
    clock = now or datetime.now(timezone.utc)
    domain_enum = domain if isinstance(domain, DataDomain) else DataDomain(
        str(domain).strip().lower()
    )
    if parsed.actor_id != actor_id.strip():
        raise DataGovernanceError(
            "DAT-005 grant actor_id mismatch",
            reason="actor_mismatch",
            requirement_id=DAT005_REQUIREMENT_ID,
        )
    if parsed.domain != domain_enum:
        raise DataGovernanceError(
            "DAT-005 grant domain mismatch",
            reason="domain_mismatch",
            requirement_id=DAT005_REQUIREMENT_ID,
        )
    if parsed.resource_id != resource_id:
        raise DataGovernanceError(
            "DAT-005 grant resource_id mismatch",
            reason="resource_mismatch",
            requirement_id=DAT005_REQUIREMENT_ID,
        )
    if permission.strip().lower() not in {p.lower() for p in parsed.permissions}:
        raise DataGovernanceError(
            f"DAT-005 permission {permission!r} not granted",
            reason="permission_denied",
            requirement_id=DAT005_REQUIREMENT_ID,
        )
    if clock >= parsed.expires_at:
        raise DataGovernanceError(
            "DAT-005 access grant expired",
            reason="grant_expired",
            requirement_id=DAT005_REQUIREMENT_ID,
        )
    return {
        "requirement_id": DAT005_REQUIREMENT_ID,
        "grant_id": parsed.grant_id,
        "actor_id": parsed.actor_id,
        "reviewed_by": parsed.reviewed_by,
        "time_bounded": True,
        "attributable": True,
        "qualified": False,
    }


def require_retention_policy_for_data_class(
    policy: RetentionPolicy | Mapping[str, Any] | None,
    *,
    data_class: DataClass | str,
) -> dict[str, Any]:
    """DAT-006: every data class MUST have retention/deletion/export handling."""
    if policy is None:
        raise DataGovernanceError(
            f"DAT-006 requires retention policy for data class {data_class!r}",
            reason="missing_retention_policy",
            requirement_id=DAT006_REQUIREMENT_ID,
        )
    parsed = (
        policy
        if isinstance(policy, RetentionPolicy)
        else RetentionPolicy(
            data_class=(
                policy["data_class"]
                if isinstance(policy.get("data_class"), DataClass)
                else DataClass(str(policy.get("data_class", "")).strip().lower())
            ),
            retention_days=int(policy.get("retention_days", -1)),
            deletion_procedure=str(policy.get("deletion_procedure", "")),
            legal_hold_supported=bool(policy.get("legal_hold_supported")),
            export_procedure=str(policy.get("export_procedure", "")),
            derived_data_procedure=str(policy.get("derived_data_procedure", "")),
        )
    )
    expected = (
        data_class
        if isinstance(data_class, DataClass)
        else DataClass(str(data_class).strip().lower())
    )
    if parsed.data_class != expected:
        raise DataGovernanceError(
            f"DAT-006 policy data_class {parsed.data_class.value!r} does not "
            f"match requested {expected.value!r}",
            reason="data_class_mismatch",
            requirement_id=DAT006_REQUIREMENT_ID,
        )
    return {
        "requirement_id": DAT006_REQUIREMENT_ID,
        "data_class": parsed.data_class.value,
        "retention_days": parsed.retention_days,
        "legal_hold_supported": parsed.legal_hold_supported,
        "deletion_procedure": parsed.deletion_procedure,
        "export_procedure": parsed.export_procedure,
        "derived_data_procedure": parsed.derived_data_procedure,
        "qualified": False,
    }


def require_retention_coverage(
    policies: Sequence[RetentionPolicy | Mapping[str, Any]] | None,
    *,
    required_classes: Sequence[DataClass] | None = None,
) -> dict[str, Any]:
    """DAT-006: refuse missing retention policies for required data classes."""
    required = tuple(required_classes or tuple(DataClass))
    if policies is None:
        raise DataGovernanceError(
            "DAT-006 requires retention policies",
            reason="missing_policies",
            requirement_id=DAT006_REQUIREMENT_ID,
        )
    covered: set[DataClass] = set()
    payloads: list[dict[str, Any]] = []
    for policy in policies:
        parsed = require_retention_policy_for_data_class(
            policy,
            data_class=(
                policy.data_class
                if isinstance(policy, RetentionPolicy)
                else str(
                    (policy.get("data_class") if isinstance(policy, Mapping) else "")
                )
            ),
        )
        covered.add(DataClass(parsed["data_class"]))
        payloads.append(parsed)
    missing = sorted(c.value for c in required if c not in covered)
    if missing:
        raise DataGovernanceError(
            f"DAT-006 missing retention policies for: {missing}",
            reason="incomplete_coverage",
            requirement_id=DAT006_REQUIREMENT_ID,
        )
    return {
        "requirement_id": DAT006_REQUIREMENT_ID,
        "covered_classes": sorted(c.value for c in covered),
        "policy_count": len(payloads),
        "qualified": False,
    }


def require_deletion_tombstone(
    tombstone: EvidenceTombstone | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """DAT-008: evidence deletion MUST preserve a non-sensitive tombstone."""
    if tombstone is None:
        raise DataGovernanceError(
            "DAT-008 requires a non-sensitive deletion tombstone",
            reason="missing_tombstone",
            requirement_id=DAT008_REQUIREMENT_ID,
        )
    parsed = (
        tombstone
        if isinstance(tombstone, EvidenceTombstone)
        else EvidenceTombstone(
            bundle_id=str(tombstone.get("bundle_id", "")),
            deleted_at=(
                tombstone["deleted_at"]
                if isinstance(tombstone.get("deleted_at"), datetime)
                else datetime.fromisoformat(
                    str(tombstone.get("deleted_at", "")).replace("Z", "+00:00")
                )
            ),
            deletion_reason=str(tombstone.get("deletion_reason", "")),
            prior_manifest_digest=str(tombstone.get("prior_manifest_digest", "")),
            actor_id=str(tombstone.get("actor_id", "")),
            sensitive_residual=bool(tombstone.get("sensitive_residual", False)),
        )
    )
    return {
        "requirement_id": DAT008_REQUIREMENT_ID,
        "bundle_id": parsed.bundle_id,
        "deletion_reason": parsed.deletion_reason,
        "prior_manifest_digest": parsed.prior_manifest_digest,
        "actor_id": parsed.actor_id,
        "complete_bundle": False,
        "tombstone": True,
        "qualified": False,
    }
