"""Failover / crash privileged-action tracking (RUN-010) and sealed immutability (RUN-012)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.evidence.provenance import (
    ContentAddressedArtifact,
    TamperEvidentManifest,
    require_canonical_sealed_serialization,
    require_content_addressed_manifest,
)

RUN010_REQUIREMENT_ID = "RUN-010"
RUN012_REQUIREMENT_ID = "RUN-012"


class FailoverTrackingError(ValueError):
    """Raised when failover creates untracked privileged actions (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RUN010_REQUIREMENT_ID


class SealImmutabilityError(ValueError):
    """Raised when sealed runs are mutated in place (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RUN012_REQUIREMENT_ID


class FailoverEventKind(str, Enum):
    """RUN-010 disruption kinds that must not yield untracked privilege."""

    CRASH = "crash"
    PARTITION = "partition"
    LEASE_EXPIRY = "lease_expiry"
    ORCHESTRATOR_FAILOVER = "orchestrator_failover"


@dataclass(frozen=True)
class PrivilegedActionRecord:
    """Tracked privileged action across failover boundaries."""

    action_id: str
    action_type: str
    tracked: bool
    recorded_at: datetime
    requirement_id: str = RUN010_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.action_id.strip() or not self.action_type.strip():
            raise FailoverTrackingError(
                "RUN-010 action_id and action_type are required",
                reason="incomplete_action",
            )
        if self.recorded_at.tzinfo is None:
            raise FailoverTrackingError(
                "RUN-010 recorded_at must be timezone-aware",
                reason="naive_timestamp",
            )


@dataclass(frozen=True)
class FailoverEvent:
    """One crash/partition/lease/failover event with privileged-action audit."""

    event_id: str
    kind: FailoverEventKind
    privileged_actions: tuple[PrivilegedActionRecord, ...]
    requirement_id: str = RUN010_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.event_id.strip():
            raise FailoverTrackingError(
                "RUN-010 event_id is required",
                reason="missing_event_id",
            )


def refuse_untracked_privileged_action(
    event: FailoverEvent | Mapping[str, Any] | None,
) -> None:
    """RUN-010: crash/partition/lease/failover MUST NOT create untracked privilege."""
    if event is None:
        raise FailoverTrackingError(
            "RUN-010 requires a failover event record",
            reason="missing_event",
        )
    if isinstance(event, FailoverEvent):
        actions = event.privileged_actions
        event_id = event.event_id
    else:
        raw_actions = event.get("privileged_actions") or ()
        actions = tuple(raw_actions)
        event_id = str(event.get("event_id", ""))
    if not actions:
        raise FailoverTrackingError(
            f"RUN-010 failover event {event_id!r} declares no privileged-action audit",
            reason="missing_action_audit",
        )
    for raw in actions:
        if isinstance(raw, PrivilegedActionRecord):
            tracked = raw.tracked
            action_id = raw.action_id
        else:
            tracked = bool(raw.get("tracked", False))
            action_id = str(raw.get("action_id", ""))
        if not tracked:
            raise FailoverTrackingError(
                f"RUN-010 refuses untracked privileged action {action_id!r} "
                f"during failover {event_id!r}",
                reason="untracked_privileged_action",
            )


def require_failover_action_tracking(
    events: Sequence[FailoverEvent | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """RUN-010: validate privileged actions remain tracked across failover events."""
    if events is None or not events:
        raise FailoverTrackingError(
            "RUN-010 requires failover event records",
            reason="missing_events",
        )
    parsed_count = 0
    for raw in events:
        refuse_untracked_privileged_action(raw)
        parsed_count += 1
    return {
        "requirement_id": RUN010_REQUIREMENT_ID,
        "event_count": parsed_count,
        "no_untracked_privilege": True,
        "qualified": False,
    }


@dataclass(frozen=True)
class SealedRunRecord:
    """Immutable sealed run; corrections are new linked records (RUN-012)."""

    run_id: str
    seal_digest: str
    sealed_at: datetime
    payload: Mapping[str, Any]
    requirement_id: str = RUN012_REQUIREMENT_ID
    provenance_gates: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if not self.run_id.strip() or not self.seal_digest.strip():
            raise SealImmutabilityError(
                "RUN-012 run_id and seal_digest are required",
                reason="incomplete_seal",
            )
        if self.sealed_at.tzinfo is None:
            raise SealImmutabilityError(
                "RUN-012 sealed_at must be timezone-aware",
                reason="naive_timestamp",
            )


@dataclass(frozen=True)
class SealedRunCorrection:
    """Correction as a new linked record, not an in-place mutation."""

    correction_id: str
    sealed_run_id: str
    prior_seal_digest: str
    new_seal_digest: str
    rationale: str
    recorded_at: datetime
    requirement_id: str = RUN012_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.correction_id.strip():
            raise SealImmutabilityError(
                "RUN-012 correction_id is required",
                reason="missing_correction_id",
            )
        if self.prior_seal_digest.strip() == self.new_seal_digest.strip():
            raise SealImmutabilityError(
                "RUN-012 correction must produce a new seal digest",
                reason="unchanged_digest",
            )
        if not self.rationale.strip():
            raise SealImmutabilityError(
                "RUN-012 correction rationale is required",
                reason="missing_rationale",
            )


@dataclass
class SealedRunStore:
    """In-memory sealed run store enforcing immutability (RUN-012 stub)."""

    sealed: dict[str, SealedRunRecord] = field(default_factory=dict)
    corrections: list[SealedRunCorrection] = field(default_factory=list)
    requirement_id: str = RUN012_REQUIREMENT_ID

    def seal(
        self,
        record: SealedRunRecord,
        *,
        provenance_manifest: TamperEvidentManifest | Mapping[str, Any] | None = None,
        require_prv_gates: bool = True,
        allow_skip_prv_gates_for_tests: bool = False,
    ) -> dict[str, Any]:
        if record.run_id in self.sealed:
            raise SealImmutabilityError(
                f"RUN-012 run {record.run_id!r} is already sealed",
                reason="duplicate_seal",
            )
        expected = content_digest(dict(record.payload))
        if record.seal_digest != expected:
            raise SealImmutabilityError(
                "RUN-012 seal_digest does not match payload",
                reason="digest_mismatch",
            )
        if not require_prv_gates and not allow_skip_prv_gates_for_tests:
            raise SealImmutabilityError(
                "production seal path cannot silently skip PRV gates; "
                "pass allow_skip_prv_gates_for_tests=True only in unit tests",
                reason="prv_gates_required",
            )
        gates: dict[str, Any] = {}
        sealed_record = record
        if require_prv_gates:
            gates = apply_seal_provenance_gates(
                dict(record.payload),
                run_id=record.run_id,
                seal_digest=record.seal_digest,
                provenance_manifest=provenance_manifest,
            )
            if record.provenance_gates is None:
                sealed_record = SealedRunRecord(
                    run_id=record.run_id,
                    seal_digest=record.seal_digest,
                    sealed_at=record.sealed_at,
                    payload=record.payload,
                    requirement_id=record.requirement_id,
                    provenance_gates=MappingProxyType(gates),
                )
        self.sealed[sealed_record.run_id] = sealed_record
        return {
            "requirement_id": RUN012_REQUIREMENT_ID,
            "run_id": sealed_record.run_id,
            "sealed": True,
            "provenance_gates": gates or dict(sealed_record.provenance_gates or {}),
            "qualified": False,
        }

    def refuse_inplace_mutation(self, run_id: str, **_updates: Any) -> None:
        if run_id in self.sealed:
            raise SealImmutabilityError(
                f"RUN-012 sealed run {run_id!r} is immutable; "
                "corrections MUST be new linked records",
                reason="inplace_mutation_refused",
            )
        raise SealImmutabilityError(
            f"RUN-012 unknown sealed run {run_id!r}",
            reason="unknown_run",
        )

    def append_correction(self, correction: SealedRunCorrection) -> None:
        existing = self.sealed.get(correction.sealed_run_id)
        if existing is None:
            raise SealImmutabilityError(
                f"RUN-012 unknown sealed run {correction.sealed_run_id!r}",
                reason="unknown_run",
            )
        if existing.seal_digest != correction.prior_seal_digest:
            raise SealImmutabilityError(
                "RUN-012 correction prior_seal_digest does not match sealed run",
                reason="prior_digest_mismatch",
            )
        self.corrections.append(correction)


def require_sealed_run_immutability(
    store: SealedRunStore,
    *,
    run_id: str,
) -> dict[str, Any]:
    """RUN-012: sealed run present and immutable; corrections are linked records."""
    record = store.sealed.get(run_id)
    if record is None:
        raise SealImmutabilityError(
            f"RUN-012 sealed run {run_id!r} not found",
            reason="unknown_run",
        )
    expected_digest = content_digest(dict(record.payload))
    if record.seal_digest != expected_digest:
        raise SealImmutabilityError(
            f"RUN-012 sealed run {run_id!r} payload no longer matches seal_digest",
            reason="seal_tampered",
        )
    linked = [c for c in store.corrections if c.sealed_run_id == run_id]
    return {
        "requirement_id": RUN012_REQUIREMENT_ID,
        "run_id": run_id,
        "seal_digest": record.seal_digest,
        "immutable": True,
        "linked_correction_count": len(linked),
        "qualified": False,
    }


def apply_seal_provenance_gates(
    payload: Mapping[str, Any],
    *,
    run_id: str,
    seal_digest: str | None = None,
    provenance_manifest: TamperEvidentManifest | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Wire PRV-001/002 into the seal path (fail closed; not qualified)."""
    if not run_id.strip():
        raise SealImmutabilityError(
            "seal provenance gates require run_id",
            reason="missing_run_id",
        )
    payload_dict = dict(payload)
    prv001 = require_canonical_sealed_serialization(payload_dict)
    digest = seal_digest or content_digest(payload_dict)
    if digest != content_digest(payload_dict):
        raise SealImmutabilityError(
            "seal_digest does not match canonical payload digest",
            reason="digest_mismatch",
        )
    if provenance_manifest is None:
        provenance_manifest = TamperEvidentManifest(
            manifest_id=f"seal-{run_id.strip()}",
            artifacts=[
                ContentAddressedArtifact(
                    digest=digest,
                    relpath=f"runs/{run_id.strip()}.json",
                    media_type="application/json",
                )
            ],
        ).seal()
    prv002 = require_content_addressed_manifest(provenance_manifest)
    return {
        "PRV-001": prv001,
        "PRV-002": prv002,
        "qualified": False,
    }


def seal_run_payload(
    *,
    run_id: str,
    payload: Mapping[str, Any],
    sealed_at: datetime | None = None,
    provenance_manifest: TamperEvidentManifest | Mapping[str, Any] | None = None,
    require_prv_gates: bool = True,
    allow_skip_prv_gates_for_tests: bool = False,
) -> SealedRunRecord:
    """Helper to build a sealed run record with content digest and PRV gates.

    Production paths always run PRV-001/002. Skipping requires an explicit
    ``allow_skip_prv_gates_for_tests=True`` opt-in (unit tests only).
    """
    if not require_prv_gates and not allow_skip_prv_gates_for_tests:
        raise SealImmutabilityError(
            "production seal helper cannot silently skip PRV gates; "
            "pass allow_skip_prv_gates_for_tests=True only in unit tests",
            reason="prv_gates_required",
        )
    payload_dict = dict(payload)
    digest = content_digest(payload_dict)
    gates: Mapping[str, Any] | None = None
    if require_prv_gates:
        gates = apply_seal_provenance_gates(
            payload_dict,
            run_id=run_id,
            seal_digest=digest,
            provenance_manifest=provenance_manifest,
        )
    frozen_payload = MappingProxyType(payload_dict)
    return SealedRunRecord(
        run_id=run_id,
        seal_digest=digest,
        sealed_at=sealed_at or datetime.now(timezone.utc),
        payload=frozen_payload,
        provenance_gates=MappingProxyType(dict(gates)) if gates is not None else None,
    )
