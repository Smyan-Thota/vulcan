"""Provenance and integrity deepen stubs (PRV-001/002/005/006/007/008).

Builds on ``canonical``, ``bundle``, and ``signing`` modules. All gates fail
closed and return ``qualified: False``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.canonical import canonical_json, content_digest
from vulcan_continuum.evidence.signing import (
    BundleSignature,
    LocalTestSigningKey,
    SignatureTrustStore,
)

PRV001_REQUIREMENT_ID = "PRV-001"
PRV002_REQUIREMENT_ID = "PRV-002"
PRV005_REQUIREMENT_ID = "PRV-005"
PRV006_REQUIREMENT_ID = "PRV-006"
PRV007_REQUIREMENT_ID = "PRV-007"
PRV008_REQUIREMENT_ID = "PRV-008"

CANONICAL_SERIALIZATION_PROFILE = "rfc8785-compatible-json-v1"

REQUIRED_PROVENANCE_NODE_KINDS: frozenset[str] = frozenset(
    {
        "build",
        "environment",
        "policy",
        "adapter",
        "oracle",
        "benchmark",
        "analysis",
    }
)

INTOTO_PREDICATE_TYPES: frozenset[str] = frozenset(
    {
        "https://slsa.dev/provenance/v1",
        "https://in-toto.io/Statement/v1",
    }
)

SBOM_FORMATS: frozenset[str] = frozenset({"spdx", "cyclonedx"})


class ProvenanceIntegrityError(ValueError):
    """Raised when provenance/integrity requirements fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class KeyLifecycleState(str, Enum):
    """PRV-008 key lifecycle states."""

    ACTIVE = "active"
    ROTATED = "rotated"
    REVOKED = "revoked"
    COMPROMISED = "compromised"


@dataclass(frozen=True)
class ContentAddressedArtifact:
    """One content-addressed artifact entry (PRV-002)."""

    digest: str
    relpath: str
    media_type: str = "application/octet-stream"
    requirement_id: str = PRV002_REQUIREMENT_ID

    def __post_init__(self) -> None:
        lowered = self.digest.lower()
        if len(lowered) != 64 or any(c not in "0123456789abcdef" for c in lowered):
            raise ProvenanceIntegrityError(
                "PRV-002 artifact digest must be 64-char lowercase hex SHA-256",
                reason="invalid_digest",
                requirement_id=PRV002_REQUIREMENT_ID,
            )
        if not self.relpath.strip():
            raise ProvenanceIntegrityError(
                "PRV-002 artifact relpath is required",
                reason="missing_relpath",
                requirement_id=PRV002_REQUIREMENT_ID,
            )


@dataclass
class TamperEvidentManifest:
    """Tamper-evident manifest over content-addressed artifacts (PRV-002)."""

    manifest_id: str
    artifacts: list[ContentAddressedArtifact] = field(default_factory=list)
    manifest_digest: str | None = None
    requirement_id: str = PRV002_REQUIREMENT_ID

    def digest_payload(self) -> dict[str, Any]:
        return {
            "manifest_id": self.manifest_id,
            "artifacts": [
                {
                    "digest": a.digest,
                    "media_type": a.media_type,
                    "relpath": a.relpath,
                }
                for a in sorted(self.artifacts, key=lambda x: x.digest)
            ],
            "requirement_id": self.requirement_id,
        }

    def seal(self) -> TamperEvidentManifest:
        digest = content_digest(self.digest_payload())
        self.manifest_digest = digest
        return self


@dataclass(frozen=True)
class ProvenanceNode:
    """One node in a reconstructable dependency graph (PRV-005)."""

    node_kind: str
    node_id: str
    content_digest: str
    depends_on: tuple[str, ...] = ()
    requirement_id: str = PRV005_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if self.node_kind not in REQUIRED_PROVENANCE_NODE_KINDS:
            raise ProvenanceIntegrityError(
                f"PRV-005 unknown provenance node kind: {self.node_kind!r}",
                reason="unknown_node_kind",
                requirement_id=PRV005_REQUIREMENT_ID,
            )
        if not self.node_id.strip():
            raise ProvenanceIntegrityError(
                "PRV-005 node_id is required",
                reason="missing_node_id",
                requirement_id=PRV005_REQUIREMENT_ID,
            )
        lowered = self.content_digest.lower()
        if len(lowered) != 64 or any(c not in "0123456789abcdef" for c in lowered):
            raise ProvenanceIntegrityError(
                "PRV-005 content_digest must be 64-char lowercase hex SHA-256",
                reason="invalid_digest",
                requirement_id=PRV005_REQUIREMENT_ID,
            )


@dataclass(frozen=True)
class SupplyChainAttestation:
    """in-toto / SLSA predicate stub (PRV-006)."""

    predicate_type: str
    subject_digest: str
    predicate: dict[str, Any]
    requirement_id: str = PRV006_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if self.predicate_type not in INTOTO_PREDICATE_TYPES:
            raise ProvenanceIntegrityError(
                f"PRV-006 predicate_type must be interoperable in-toto/SLSA, "
                f"got {self.predicate_type!r}",
                reason="unsupported_predicate_type",
                requirement_id=PRV006_REQUIREMENT_ID,
            )
        if not self.predicate:
            raise ProvenanceIntegrityError(
                "PRV-006 predicate body is required",
                reason="missing_predicate",
                requirement_id=PRV006_REQUIREMENT_ID,
            )


@dataclass(frozen=True)
class SbomInventory:
    """SPDX or CycloneDX inventory with declared limitations (PRV-007)."""

    format: str
    inventory_id: str
    components: tuple[str, ...]
    limitations: tuple[str, ...]
    requirement_id: str = PRV007_REQUIREMENT_ID

    def __post_init__(self) -> None:
        fmt = self.format.strip().lower()
        if fmt not in SBOM_FORMATS:
            raise ProvenanceIntegrityError(
                f"PRV-007 SBOM format must be spdx or cyclonedx, got {self.format!r}",
                reason="unsupported_sbom_format",
                requirement_id=PRV007_REQUIREMENT_ID,
            )
        object.__setattr__(self, "format", fmt)
        if not self.inventory_id.strip():
            raise ProvenanceIntegrityError(
                "PRV-007 inventory_id is required",
                reason="missing_inventory_id",
                requirement_id=PRV007_REQUIREMENT_ID,
            )
        if not self.components:
            raise ProvenanceIntegrityError(
                "PRV-007 components list is required",
                reason="missing_components",
                requirement_id=PRV007_REQUIREMENT_ID,
            )
        if not self.limitations:
            raise ProvenanceIntegrityError(
                "PRV-007 declared limitations are required",
                reason="missing_limitations",
                requirement_id=PRV007_REQUIREMENT_ID,
            )


@dataclass(frozen=True)
class KeyLifecycleRecord:
    """PRV-008 key rotation/revocation/compromise lifecycle record."""

    key_id: str
    identity_id: str
    state: KeyLifecycleState
    effective_at: datetime
    superseded_by: str | None = None
    compromise_detected_at: datetime | None = None
    requirement_id: str = PRV008_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.key_id.strip() or not self.identity_id.strip():
            raise ProvenanceIntegrityError(
                "PRV-008 key_id and identity_id are required",
                reason="missing_key_identity",
                requirement_id=PRV008_REQUIREMENT_ID,
            )
        if self.effective_at.tzinfo is None:
            raise ProvenanceIntegrityError(
                "PRV-008 effective_at must be timezone-aware",
                reason="naive_timestamp",
                requirement_id=PRV008_REQUIREMENT_ID,
            )
        if self.state is KeyLifecycleState.COMPROMISED and self.compromise_detected_at is None:
            raise ProvenanceIntegrityError(
                "PRV-008 compromised keys require compromise_detected_at",
                reason="missing_compromise_timestamp",
                requirement_id=PRV008_REQUIREMENT_ID,
            )


@dataclass
class KeyLifecycleRegistry:
    """PRV-008 registry for rotation, revocation, and historical verification."""

    records: list[KeyLifecycleRecord] = field(default_factory=list)
    requirement_id: str = PRV008_REQUIREMENT_ID

    def register(self, record: KeyLifecycleRecord) -> None:
        for existing in self.records:
            if existing.key_id == record.key_id and existing.state is record.state:
                raise ProvenanceIntegrityError(
                    f"PRV-008 duplicate lifecycle record for {record.key_id!r}",
                    reason="duplicate_record",
                    requirement_id=PRV008_REQUIREMENT_ID,
                )
        self.records.append(record)

    def active_key_ids(self, *, now: datetime | None = None) -> frozenset[str]:
        clock = now or datetime.now(timezone.utc)
        active: set[str] = set()
        for record in sorted(self.records, key=lambda r: r.effective_at):
            if record.effective_at > clock:
                continue
            if record.state is KeyLifecycleState.ACTIVE:
                active.add(record.key_id)
            elif record.state in (
                KeyLifecycleState.REVOKED,
                KeyLifecycleState.COMPROMISED,
                KeyLifecycleState.ROTATED,
            ):
                active.discard(record.key_id)
                if record.superseded_by:
                    active.add(record.superseded_by)
        return frozenset(active)


def require_canonical_sealed_serialization(
    payload: dict[str, Any] | list[Any] | None,
) -> dict[str, Any]:
    """PRV-001: sealed evidence uses RFC 8785-compatible canonical JSON."""
    if payload is None:
        raise ProvenanceIntegrityError(
            "PRV-001 requires a payload to canonicalize",
            reason="missing_payload",
            requirement_id=PRV001_REQUIREMENT_ID,
        )
    canonical = canonical_json(payload)
    digest = content_digest(payload)
    round_trip = json.loads(canonical)
    if canonical_json(round_trip) != canonical:
        raise ProvenanceIntegrityError(
            "PRV-001 payload is not RFC 8785-compatible under canonical profile",
            reason="non_canonical_payload",
            requirement_id=PRV001_REQUIREMENT_ID,
        )
    return {
        "requirement_id": PRV001_REQUIREMENT_ID,
        "canonical_profile": CANONICAL_SERIALIZATION_PROFILE,
        "canonical_bytes_length": len(canonical.encode("utf-8")),
        "content_digest": digest,
        "qualified": False,
    }


def require_content_addressed_manifest(
    manifest: TamperEvidentManifest | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """PRV-002: artifacts are content-addressed and covered by tamper-evident manifest."""
    if manifest is None:
        raise ProvenanceIntegrityError(
            "PRV-002 requires a tamper-evident manifest",
            reason="missing_manifest",
            requirement_id=PRV002_REQUIREMENT_ID,
        )
    if isinstance(manifest, Mapping):
        artifacts_raw = manifest.get("artifacts")
        if not isinstance(artifacts_raw, list) or not artifacts_raw:
            raise ProvenanceIntegrityError(
                "PRV-002 manifest artifacts must be a non-empty list",
                reason="missing_artifacts",
                requirement_id=PRV002_REQUIREMENT_ID,
            )
        parsed = TamperEvidentManifest(
            manifest_id=str(manifest.get("manifest_id", "")),
            artifacts=[
                ContentAddressedArtifact(
                    digest=str(a["digest"]),
                    relpath=str(a["relpath"]),
                    media_type=str(a.get("media_type", "application/octet-stream")),
                )
                for a in artifacts_raw
            ],
            manifest_digest=(
                str(manifest["manifest_digest"])
                if manifest.get("manifest_digest") is not None
                else None
            ),
        )
    else:
        parsed = manifest
    if not parsed.artifacts:
        raise ProvenanceIntegrityError(
            "PRV-002 manifest must reference at least one artifact",
            reason="missing_artifacts",
            requirement_id=PRV002_REQUIREMENT_ID,
        )
    sealed = parsed if parsed.manifest_digest is not None else parsed.seal()
    if sealed.manifest_digest is None:
        raise ProvenanceIntegrityError(
            "PRV-002 manifest_digest is required",
            reason="missing_manifest_digest",
            requirement_id=PRV002_REQUIREMENT_ID,
        )
    expected = content_digest(sealed.digest_payload())
    if sealed.manifest_digest != expected:
        raise ProvenanceIntegrityError(
            "PRV-002 manifest_digest mismatch (tampered manifest)",
            reason="manifest_digest_mismatch",
            requirement_id=PRV002_REQUIREMENT_ID,
        )
    return {
        "requirement_id": PRV002_REQUIREMENT_ID,
        "manifest_id": sealed.manifest_id,
        "artifact_count": len(sealed.artifacts),
        "manifest_digest": sealed.manifest_digest,
        "content_addressed": True,
        "tamper_evident": True,
        "qualified": False,
    }


def require_dependency_graph_reconstructable(
    nodes: Sequence[ProvenanceNode | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """PRV-005: provenance sufficient to reconstruct the dependency graph."""
    if nodes is None or not nodes:
        raise ProvenanceIntegrityError(
            "PRV-005 requires provenance nodes",
            reason="missing_nodes",
            requirement_id=PRV005_REQUIREMENT_ID,
        )
    parsed: list[ProvenanceNode] = []
    for raw in nodes:
        if isinstance(raw, ProvenanceNode):
            parsed.append(raw)
        else:
            parsed.append(
                ProvenanceNode(
                    node_kind=str(raw.get("node_kind", "")),
                    node_id=str(raw.get("node_id", "")),
                    content_digest=str(raw.get("content_digest", "")),
                    depends_on=tuple(str(d) for d in (raw.get("depends_on") or ())),
                )
            )
    kinds = {n.node_kind for n in parsed}
    missing = sorted(REQUIRED_PROVENANCE_NODE_KINDS - kinds)
    if missing:
        raise ProvenanceIntegrityError(
            f"PRV-005 missing required provenance node kinds: {', '.join(missing)}",
            reason="incomplete_graph",
            requirement_id=PRV005_REQUIREMENT_ID,
        )
    node_ids = {n.node_id for n in parsed}
    for node in parsed:
        for dep in node.depends_on:
            if dep not in node_ids:
                raise ProvenanceIntegrityError(
                    f"PRV-005 dangling dependency {dep!r} on node {node.node_id!r}",
                    reason="dangling_dependency",
                    requirement_id=PRV005_REQUIREMENT_ID,
                )
    return {
        "requirement_id": PRV005_REQUIREMENT_ID,
        "node_count": len(parsed),
        "node_kinds": sorted(kinds),
        "reconstructable": True,
        "qualified": False,
    }


def require_supply_chain_attestation(
    attestation: SupplyChainAttestation | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """PRV-006: interoperable in-toto / SLSA predicate stub."""
    if attestation is None:
        raise ProvenanceIntegrityError(
            "PRV-006 requires a supply-chain attestation",
            reason="missing_attestation",
            requirement_id=PRV006_REQUIREMENT_ID,
        )
    if isinstance(attestation, Mapping):
        parsed = SupplyChainAttestation(
            predicate_type=str(attestation.get("predicate_type", "")),
            subject_digest=str(attestation.get("subject_digest", "")),
            predicate=dict(attestation.get("predicate") or {}),
        )
    else:
        parsed = attestation
    subject = parsed.subject_digest.lower()
    if len(subject) != 64 or any(c not in "0123456789abcdef" for c in subject):
        raise ProvenanceIntegrityError(
            "PRV-006 subject_digest must be 64-char lowercase hex SHA-256",
            reason="invalid_subject_digest",
            requirement_id=PRV006_REQUIREMENT_ID,
        )
    return {
        "requirement_id": PRV006_REQUIREMENT_ID,
        "predicate_type": parsed.predicate_type,
        "subject_digest": subject,
        "interoperable": True,
        "qualified": False,
    }


def require_sbom_inventory(
    inventory: SbomInventory | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """PRV-007: SPDX/CycloneDX inventory with declared limitations."""
    if inventory is None:
        raise ProvenanceIntegrityError(
            "PRV-007 requires an SBOM inventory",
            reason="missing_inventory",
            requirement_id=PRV007_REQUIREMENT_ID,
        )
    if isinstance(inventory, Mapping):
        parsed = SbomInventory(
            format=str(inventory.get("format", "")),
            inventory_id=str(inventory.get("inventory_id", "")),
            components=tuple(str(c) for c in (inventory.get("components") or ())),
            limitations=tuple(str(l) for l in (inventory.get("limitations") or ())),
        )
    else:
        parsed = inventory
    return {
        "requirement_id": PRV007_REQUIREMENT_ID,
        "format": parsed.format,
        "inventory_id": parsed.inventory_id,
        "component_count": len(parsed.components),
        "limitations": list(parsed.limitations),
        "qualified": False,
    }


def refuse_revoked_or_compromised_key(
    registry: KeyLifecycleRegistry | None,
    *,
    key_id: str,
    now: datetime | None = None,
    allow_historical: bool = False,
) -> None:
    """PRV-008: refuse new verification with revoked/compromised keys."""
    if registry is None:
        raise ProvenanceIntegrityError(
            "PRV-008 requires a key lifecycle registry",
            reason="missing_registry",
            requirement_id=PRV008_REQUIREMENT_ID,
        )
    clock = now or datetime.now(timezone.utc)
    latest: KeyLifecycleRecord | None = None
    for record in registry.records:
        if record.key_id != key_id:
            continue
        if record.effective_at > clock:
            continue
        if latest is None or record.effective_at >= latest.effective_at:
            latest = record
    if latest is None:
        raise ProvenanceIntegrityError(
            f"PRV-008 unknown key_id {key_id!r}",
            reason="unknown_key",
            requirement_id=PRV008_REQUIREMENT_ID,
        )
    if latest.state in (KeyLifecycleState.REVOKED, KeyLifecycleState.COMPROMISED):
        if allow_historical:
            return
        raise ProvenanceIntegrityError(
            f"PRV-008 key {key_id!r} is {latest.state.value}; refuse new verification",
            reason=f"key_{latest.state.value}",
            requirement_id=PRV008_REQUIREMENT_ID,
        )


def verify_signature_with_key_lifecycle(
    *,
    manifest_digest: str,
    signature: BundleSignature,
    trust_store: SignatureTrustStore,
    lifecycle_registry: KeyLifecycleRegistry,
    now: datetime | None = None,
    allow_historical: bool = False,
) -> dict[str, Any]:
    """PRV-008: historical verification respects rotation/revocation state."""
    refuse_revoked_or_compromised_key(
        lifecycle_registry,
        key_id=signature.key_id,
        now=now,
        allow_historical=allow_historical,
    )
    if not trust_store.verify(manifest_digest, signature):
        raise ProvenanceIntegrityError(
            "PRV-008 signature verification failed",
            reason="signature_invalid",
            requirement_id=PRV008_REQUIREMENT_ID,
        )
    return {
        "requirement_id": PRV008_REQUIREMENT_ID,
        "key_id": signature.key_id,
        "identity_id": signature.identity_id,
        "historical": allow_historical,
        "verified": True,
        "qualified": False,
    }


def rotate_signing_key(
    registry: KeyLifecycleRegistry,
    *,
    old_key: LocalTestSigningKey,
    new_key: LocalTestSigningKey,
    effective_at: datetime | None = None,
) -> dict[str, Any]:
    """PRV-008: record key rotation with supersession link."""
    when = effective_at or datetime.now(timezone.utc)
    registry.register(
        KeyLifecycleRecord(
            key_id=old_key.key_id,
            identity_id=old_key.identity_id,
            state=KeyLifecycleState.ROTATED,
            effective_at=when,
            superseded_by=new_key.key_id,
        )
    )
    registry.register(
        KeyLifecycleRecord(
            key_id=new_key.key_id,
            identity_id=new_key.identity_id,
            state=KeyLifecycleState.ACTIVE,
            effective_at=when,
        )
    )
    return {
        "requirement_id": PRV008_REQUIREMENT_ID,
        "rotated_from": old_key.key_id,
        "rotated_to": new_key.key_id,
        "effective_at": when.isoformat(),
        "qualified": False,
    }
