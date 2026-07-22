"""Append-only public corrections and claim revocations (CLM-009)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.canonical import content_digest

CLM009_REQUIREMENT_ID = "CLM-009"


class ClaimCorrectionError(ValueError):
    """Raised when correction/revocation log invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = CLM009_REQUIREMENT_ID


class CorrectionKind(str, Enum):
    """Kinds of append-only public claim corrections."""

    CORRECTION = "correction"
    REVOCATION = "revocation"


@dataclass(frozen=True)
class ClaimCorrectionRecord:
    """One append-only, attributable correction linked to a superseded claim."""

    record_id: str
    kind: CorrectionKind
    superseded_claim_id: str
    superseded_claim_version: str
    actor_id: str
    rationale: str
    recorded_at: datetime
    replacement_claim_id: str | None = None
    replacement_claim_version: str | None = None
    requirement_id: str = CLM009_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.record_id.strip():
            raise ClaimCorrectionError(
                "CLM-009 record_id is required",
                reason="missing_record_id",
            )
        if not self.superseded_claim_id.strip() or not self.superseded_claim_version.strip():
            raise ClaimCorrectionError(
                "CLM-009 superseded claim identity is required",
                reason="missing_superseded_link",
            )
        if not self.actor_id.strip():
            raise ClaimCorrectionError(
                "CLM-009 actor_id (attribution) is required",
                reason="missing_attribution",
            )
        if not self.rationale.strip():
            raise ClaimCorrectionError(
                "CLM-009 rationale is required",
                reason="missing_rationale",
            )
        if self.recorded_at.tzinfo is None:
            raise ClaimCorrectionError(
                "CLM-009 recorded_at must be timezone-aware",
                reason="naive_timestamp",
            )
        if self.kind is CorrectionKind.CORRECTION:
            if not (
                self.replacement_claim_id
                and self.replacement_claim_id.strip()
                and self.replacement_claim_version
                and self.replacement_claim_version.strip()
            ):
                raise ClaimCorrectionError(
                    "CLM-009 corrections require replacement claim identity",
                    reason="missing_replacement_link",
                )


@dataclass
class AppendOnlyCorrectionLog:
    """Append-only public correction/revocation log (CLM-009)."""

    records: list[ClaimCorrectionRecord] = field(default_factory=list)
    _sealed_digests: list[str] = field(default_factory=list, repr=False)
    requirement_id: str = CLM009_REQUIREMENT_ID

    def append(self, record: ClaimCorrectionRecord) -> str:
        """Append a correction; returns content digest of the new record."""
        for existing in self.records:
            if existing.record_id == record.record_id:
                raise ClaimCorrectionError(
                    f"CLM-009 duplicate record_id {record.record_id!r}",
                    reason="duplicate_record_id",
                )
        digest = content_digest(_record_payload(record))
        self.records.append(record)
        self._sealed_digests.append(digest)
        return digest

    def refuse_mutation(self, record_id: str, **_updates: Any) -> None:
        """CLM-009: prior records are immutable; corrections are new appends."""
        raise ClaimCorrectionError(
            f"CLM-009 refuses mutating prior correction {record_id!r}; "
            "append a new linked record instead",
            reason="mutation_refused",
        )

    def chain_digest(self) -> str:
        """Digest over ordered record digests (tamper-evident stub)."""
        return content_digest({"records": list(self._sealed_digests)})


def _record_payload(record: ClaimCorrectionRecord) -> dict[str, Any]:
    return {
        "record_id": record.record_id,
        "kind": record.kind.value,
        "superseded_claim_id": record.superseded_claim_id,
        "superseded_claim_version": record.superseded_claim_version,
        "actor_id": record.actor_id,
        "rationale": record.rationale,
        "recorded_at": record.recorded_at.isoformat(),
        "replacement_claim_id": record.replacement_claim_id,
        "replacement_claim_version": record.replacement_claim_version,
    }


def refuse_unlinked_correction(
    record: ClaimCorrectionRecord | Mapping[str, Any] | None,
) -> None:
    """CLM-009: corrections/revocations MUST link to superseded claims."""
    if record is None:
        raise ClaimCorrectionError(
            "CLM-009 requires a correction record",
            reason="missing_record",
        )
    if isinstance(record, ClaimCorrectionRecord):
        return
    superseded_id = str(record.get("superseded_claim_id", "")).strip()
    superseded_version = str(record.get("superseded_claim_version", "")).strip()
    actor = str(record.get("actor_id", "")).strip()
    if not superseded_id or not superseded_version:
        raise ClaimCorrectionError(
            "CLM-009 superseded claim link is required",
            reason="missing_superseded_link",
        )
    if not actor:
        raise ClaimCorrectionError(
            "CLM-009 actor_id (attribution) is required",
            reason="missing_attribution",
        )


def require_append_only_corrections(
    log: AppendOnlyCorrectionLog | Sequence[ClaimCorrectionRecord | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """CLM-009: validate append-only, attributable, linked corrections."""
    if log is None:
        raise ClaimCorrectionError(
            "CLM-009 requires a correction log",
            reason="missing_log",
        )
    if isinstance(log, AppendOnlyCorrectionLog):
        records = list(log.records)
        chain = log.chain_digest() if records else ""
    else:
        records = []
        scratch = AppendOnlyCorrectionLog()
        for raw in log:
            refuse_unlinked_correction(raw)
            if isinstance(raw, ClaimCorrectionRecord):
                scratch.append(raw)
            else:
                kind_raw = str(raw.get("kind", "")).strip().lower()
                try:
                    kind = CorrectionKind(kind_raw)
                except ValueError as exc:
                    raise ClaimCorrectionError(
                        f"CLM-009 unknown correction kind: {kind_raw!r}",
                        reason="unknown_kind",
                    ) from exc
                recorded_at = raw.get("recorded_at")
                if not isinstance(recorded_at, datetime):
                    recorded_at = datetime.fromisoformat(str(recorded_at))
                scratch.append(
                    ClaimCorrectionRecord(
                        record_id=str(raw.get("record_id", "")),
                        kind=kind,
                        superseded_claim_id=str(raw.get("superseded_claim_id", "")),
                        superseded_claim_version=str(
                            raw.get("superseded_claim_version", "")
                        ),
                        actor_id=str(raw.get("actor_id", "")),
                        rationale=str(raw.get("rationale", "")),
                        recorded_at=recorded_at,
                        replacement_claim_id=(
                            str(raw["replacement_claim_id"])
                            if raw.get("replacement_claim_id") is not None
                            else None
                        ),
                        replacement_claim_version=(
                            str(raw["replacement_claim_version"])
                            if raw.get("replacement_claim_version") is not None
                            else None
                        ),
                    )
                )
        records = list(scratch.records)
        chain = scratch.chain_digest() if records else ""
    if not records:
        raise ClaimCorrectionError(
            "CLM-009 requires at least one correction/revocation record",
            reason="empty_log",
        )
    for record in records:
        refuse_unlinked_correction(record)
    kinds = {r.kind.value for r in records}
    return {
        "requirement_id": CLM009_REQUIREMENT_ID,
        "record_count": len(records),
        "kinds": sorted(kinds),
        "append_only": True,
        "attributable": True,
        "linked_to_superseded": True,
        "chain_digest": chain,
        "qualified": False,
    }


def append_public_correction(
    log: AppendOnlyCorrectionLog,
    *,
    record_id: str,
    kind: CorrectionKind | str,
    superseded_claim_id: str,
    superseded_claim_version: str,
    actor_id: str,
    rationale: str,
    replacement_claim_id: str | None = None,
    replacement_claim_version: str | None = None,
    recorded_at: datetime | None = None,
) -> str:
    """Helper to append a correction/revocation to a public log."""
    kind_val = kind if isinstance(kind, CorrectionKind) else CorrectionKind(str(kind))
    record = ClaimCorrectionRecord(
        record_id=record_id,
        kind=kind_val,
        superseded_claim_id=superseded_claim_id,
        superseded_claim_version=superseded_claim_version,
        actor_id=actor_id,
        rationale=rationale,
        recorded_at=recorded_at or datetime.now(timezone.utc),
        replacement_claim_id=replacement_claim_id,
        replacement_claim_version=replacement_claim_version,
    )
    return log.append(record)
