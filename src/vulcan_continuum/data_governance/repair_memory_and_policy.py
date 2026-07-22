"""Repair-memory deletion propagation and regulatory policy attributes (DAT-009/010)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.data_governance.collection import DataGovernanceError

DAT009_REQUIREMENT_ID = "DAT-009"
DAT010_REQUIREMENT_ID = "DAT-010"


class PropagationStatus(str, Enum):
    """Outcome of source-deletion propagation to derived entries."""

    PROPAGATED = "propagated"
    ALREADY_DELETED = "already_deleted"
    BLOCKED_LEGAL_HOLD = "blocked_legal_hold"


@dataclass
class RepairMemoryNode:
    """Repair memory entry with optional derived children (DAT-009)."""

    memory_id: str
    source_id: str
    derived_from: str | None = None
    deleted: bool = False
    legal_hold: bool = False
    deletion_reason: str | None = None
    deleted_at: datetime | None = None
    requirement_id: str = DAT009_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.memory_id.strip() or not self.source_id.strip():
            raise DataGovernanceError(
                "DAT-009 memory_id and source_id are required",
                reason="incomplete_memory_node",
                requirement_id=DAT009_REQUIREMENT_ID,
            )


@dataclass
class RepairMemoryGraph:
    """In-memory repair-memory graph for deletion propagation (DAT-009)."""

    nodes: dict[str, RepairMemoryNode] = field(default_factory=dict)
    requirement_id: str = DAT009_REQUIREMENT_ID

    def add(self, node: RepairMemoryNode) -> None:
        if node.memory_id in self.nodes:
            raise DataGovernanceError(
                f"DAT-009 duplicate memory_id {node.memory_id!r}",
                reason="duplicate_memory_id",
                requirement_id=DAT009_REQUIREMENT_ID,
            )
        if node.derived_from and node.derived_from not in self.nodes:
            raise DataGovernanceError(
                f"DAT-009 derived_from {node.derived_from!r} not found",
                reason="missing_parent",
                requirement_id=DAT009_REQUIREMENT_ID,
            )
        self.nodes[node.memory_id] = node

    def children_of(self, memory_id: str) -> list[RepairMemoryNode]:
        return [n for n in self.nodes.values() if n.derived_from == memory_id]


def delete_source_and_propagate(
    graph: RepairMemoryGraph,
    *,
    source_memory_id: str,
    actor_id: str,
    reason: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """DAT-009: delete a source entry and propagate to derived entries."""
    if not actor_id.strip() or not reason.strip():
        raise DataGovernanceError(
            "DAT-009 actor_id and reason are required for deletion",
            reason="missing_attribution",
            requirement_id=DAT009_REQUIREMENT_ID,
        )
    source = graph.nodes.get(source_memory_id)
    if source is None:
        raise DataGovernanceError(
            f"DAT-009 unknown memory_id {source_memory_id!r}",
            reason="unknown_memory",
            requirement_id=DAT009_REQUIREMENT_ID,
        )
    if source.legal_hold:
        raise DataGovernanceError(
            f"DAT-009 source {source_memory_id!r} is under legal hold",
            reason="legal_hold",
            requirement_id=DAT009_REQUIREMENT_ID,
        )
    clock = now or datetime.now(timezone.utc)
    propagated: list[dict[str, Any]] = []

    def _delete(node: RepairMemoryNode) -> None:
        if node.legal_hold:
            raise DataGovernanceError(
                f"DAT-009 derived entry {node.memory_id!r} is under legal hold; "
                "propagation blocked",
                reason="derived_legal_hold",
                requirement_id=DAT009_REQUIREMENT_ID,
            )
        if node.deleted:
            propagated.append(
                {
                    "memory_id": node.memory_id,
                    "status": PropagationStatus.ALREADY_DELETED.value,
                }
            )
            return
        node.deleted = True
        node.deletion_reason = reason
        node.deleted_at = clock
        propagated.append(
            {
                "memory_id": node.memory_id,
                "status": PropagationStatus.PROPAGATED.value,
            }
        )
        for child in graph.children_of(node.memory_id):
            _delete(child)

    _delete(source)
    return {
        "requirement_id": DAT009_REQUIREMENT_ID,
        "source_memory_id": source_memory_id,
        "actor_id": actor_id,
        "reason": reason,
        "propagated": propagated,
        "propagation_count": len(propagated),
        "qualified": False,
    }


def refuse_orphan_derived_after_source_deletion(
    graph: RepairMemoryGraph,
    *,
    source_memory_id: str,
) -> None:
    """DAT-009: fail closed if derived entries remain live after source deletion."""
    source = graph.nodes.get(source_memory_id)
    if source is None or not source.deleted:
        raise DataGovernanceError(
            "DAT-009 source must be deleted before orphan check",
            reason="source_not_deleted",
            requirement_id=DAT009_REQUIREMENT_ID,
        )
    live_derived = [
        n.memory_id
        for n in graph.nodes.values()
        if n.derived_from == source_memory_id and not n.deleted
    ]
    if live_derived:
        raise DataGovernanceError(
            f"DAT-009 derived entries remain live after source deletion: "
            f"{sorted(live_derived)}",
            reason="orphan_derived",
            requirement_id=DAT009_REQUIREMENT_ID,
        )


class RegulatoryConstraintKind(str, Enum):
    """DAT-010 enforceable policy attribute kinds."""

    CROSS_BORDER = "cross_border"
    REGULATED_DOMAIN = "regulated_domain"
    HUMAN_SUBJECT = "human_subject"


@dataclass(frozen=True)
class RegulatoryPolicyAttributes:
    """DAT-010: cross-border, regulated-domain, and human-subject constraints."""

    cross_border_allowed: bool
    allowed_regions: tuple[str, ...]
    regulated_domain: bool
    regulated_domain_id: str | None
    human_subject: bool
    human_subject_protocol_id: str | None
    requirement_id: str = DAT010_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if self.cross_border_allowed and not self.allowed_regions:
            raise DataGovernanceError(
                "DAT-010 cross_border_allowed requires allowed_regions",
                reason="missing_regions",
                requirement_id=DAT010_REQUIREMENT_ID,
            )
        if self.regulated_domain and not (
            self.regulated_domain_id and self.regulated_domain_id.strip()
        ):
            raise DataGovernanceError(
                "DAT-010 regulated_domain requires regulated_domain_id",
                reason="missing_regulated_domain_id",
                requirement_id=DAT010_REQUIREMENT_ID,
            )
        if self.human_subject and not (
            self.human_subject_protocol_id
            and self.human_subject_protocol_id.strip()
        ):
            raise DataGovernanceError(
                "DAT-010 human_subject requires human_subject_protocol_id",
                reason="missing_protocol_id",
                requirement_id=DAT010_REQUIREMENT_ID,
            )


@dataclass(frozen=True)
class DataHandlingContext:
    """Runtime context checked against regulatory attributes."""

    region: str
    crosses_border: bool
    regulated_domain: bool
    regulated_domain_id: str | None = None
    involves_human_subjects: bool = False
    human_subject_protocol_id: str | None = None


def require_regulatory_policy_attributes(
    attrs: RegulatoryPolicyAttributes | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """DAT-010: require enforceable regulatory policy attributes."""
    if attrs is None:
        raise DataGovernanceError(
            "DAT-010 requires regulatory policy attributes",
            reason="missing_attributes",
            requirement_id=DAT010_REQUIREMENT_ID,
        )
    parsed = (
        attrs
        if isinstance(attrs, RegulatoryPolicyAttributes)
        else RegulatoryPolicyAttributes(
            cross_border_allowed=bool(attrs.get("cross_border_allowed")),
            allowed_regions=tuple(str(r) for r in (attrs.get("allowed_regions") or ())),
            regulated_domain=bool(attrs.get("regulated_domain")),
            regulated_domain_id=(
                None
                if attrs.get("regulated_domain_id") is None
                else str(attrs.get("regulated_domain_id"))
            ),
            human_subject=bool(attrs.get("human_subject")),
            human_subject_protocol_id=(
                None
                if attrs.get("human_subject_protocol_id") is None
                else str(attrs.get("human_subject_protocol_id"))
            ),
        )
    )
    return {
        "requirement_id": DAT010_REQUIREMENT_ID,
        "cross_border_allowed": parsed.cross_border_allowed,
        "allowed_regions": list(parsed.allowed_regions),
        "regulated_domain": parsed.regulated_domain,
        "human_subject": parsed.human_subject,
        "constraint_kinds": [k.value for k in RegulatoryConstraintKind],
        "qualified": False,
    }


def enforce_regulatory_policy_attributes(
    attrs: RegulatoryPolicyAttributes | Mapping[str, Any],
    context: DataHandlingContext | Mapping[str, Any],
) -> dict[str, Any]:
    """DAT-010: fail closed when handling violates regulatory attributes."""
    parsed_attrs_payload = require_regulatory_policy_attributes(attrs)
    parsed = (
        attrs
        if isinstance(attrs, RegulatoryPolicyAttributes)
        else RegulatoryPolicyAttributes(
            cross_border_allowed=bool(attrs.get("cross_border_allowed")),
            allowed_regions=tuple(str(r) for r in (attrs.get("allowed_regions") or ())),
            regulated_domain=bool(attrs.get("regulated_domain")),
            regulated_domain_id=(
                None
                if attrs.get("regulated_domain_id") is None
                else str(attrs.get("regulated_domain_id"))
            ),
            human_subject=bool(attrs.get("human_subject")),
            human_subject_protocol_id=(
                None
                if attrs.get("human_subject_protocol_id") is None
                else str(attrs.get("human_subject_protocol_id"))
            ),
        )
    )
    ctx = (
        context
        if isinstance(context, DataHandlingContext)
        else DataHandlingContext(
            region=str(context.get("region", "")),
            crosses_border=bool(context.get("crosses_border")),
            regulated_domain=bool(context.get("regulated_domain")),
            regulated_domain_id=(
                None
                if context.get("regulated_domain_id") is None
                else str(context.get("regulated_domain_id"))
            ),
            involves_human_subjects=bool(context.get("involves_human_subjects")),
            human_subject_protocol_id=(
                None
                if context.get("human_subject_protocol_id") is None
                else str(context.get("human_subject_protocol_id"))
            ),
        )
    )
    if not ctx.region.strip():
        raise DataGovernanceError(
            "DAT-010 region is required on handling context",
            reason="missing_region",
            requirement_id=DAT010_REQUIREMENT_ID,
        )
    if ctx.crosses_border and not parsed.cross_border_allowed:
        raise DataGovernanceError(
            "DAT-010 cross-border transfer refused by policy attributes",
            reason="cross_border_denied",
            requirement_id=DAT010_REQUIREMENT_ID,
        )
    if ctx.crosses_border and ctx.region not in parsed.allowed_regions:
        raise DataGovernanceError(
            f"DAT-010 region {ctx.region!r} not in allowed_regions",
            reason="region_not_allowed",
            requirement_id=DAT010_REQUIREMENT_ID,
        )
    if ctx.regulated_domain:
        if not parsed.regulated_domain:
            raise DataGovernanceError(
                "DAT-010 regulated-domain handling refused without attribute",
                reason="regulated_domain_denied",
                requirement_id=DAT010_REQUIREMENT_ID,
            )
        if ctx.regulated_domain_id != parsed.regulated_domain_id:
            raise DataGovernanceError(
                "DAT-010 regulated_domain_id mismatch",
                reason="regulated_domain_mismatch",
                requirement_id=DAT010_REQUIREMENT_ID,
            )
    if ctx.involves_human_subjects:
        if not parsed.human_subject:
            raise DataGovernanceError(
                "DAT-010 human-subject handling refused without attribute",
                reason="human_subject_denied",
                requirement_id=DAT010_REQUIREMENT_ID,
            )
        if ctx.human_subject_protocol_id != parsed.human_subject_protocol_id:
            raise DataGovernanceError(
                "DAT-010 human_subject_protocol_id mismatch",
                reason="protocol_mismatch",
                requirement_id=DAT010_REQUIREMENT_ID,
            )
    return {
        **parsed_attrs_payload,
        "enforced": True,
        "region": ctx.region,
        "qualified": False,
    }
