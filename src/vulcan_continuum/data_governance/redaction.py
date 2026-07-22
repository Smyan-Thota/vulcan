"""Near-collection redaction and secret scrubbing (DAT-003/007)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.data_governance.collection import DataGovernanceError
from vulcan_continuum.evidence.privacy import (
    PrivacyTransformResult,
    assert_secrets_absent,
    redact_payload,
)

DAT003_REQUIREMENT_ID = "DAT-003"
DAT007_REQUIREMENT_ID = "DAT-007"


@dataclass(frozen=True)
class RedactionTransformRecord:
    """DAT-003: auditable transformation record for near-collection redaction."""

    transform_id: str
    stage: str
    original_digest: str
    redacted_digest: str
    redacted_paths: tuple[str, ...]
    actor_id: str
    recorded_at: datetime
    requirement_id: str = DAT003_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.transform_id.strip():
            raise DataGovernanceError(
                "DAT-003 transform_id is required",
                reason="missing_transform_id",
                requirement_id=DAT003_REQUIREMENT_ID,
            )
        if self.stage.strip().lower() not in {
            "collection",
            "near_collection",
            "ingress",
            "pre_persist",
        }:
            raise DataGovernanceError(
                "DAT-003 redaction MUST occur near collection "
                f"(got stage={self.stage!r})",
                reason="redaction_too_late",
                requirement_id=DAT003_REQUIREMENT_ID,
            )
        if not self.actor_id.strip():
            raise DataGovernanceError(
                "DAT-003 actor_id is required for auditability",
                reason="missing_actor",
                requirement_id=DAT003_REQUIREMENT_ID,
            )
        if self.recorded_at.tzinfo is None:
            raise DataGovernanceError(
                "DAT-003 recorded_at must be timezone-aware",
                reason="naive_timestamp",
                requirement_id=DAT003_REQUIREMENT_ID,
            )
        if len(self.original_digest) != 64 or len(self.redacted_digest) != 64:
            raise DataGovernanceError(
                "DAT-003 digests must be 64-char SHA-256 hex",
                reason="invalid_digest",
                requirement_id=DAT003_REQUIREMENT_ID,
            )


@dataclass
class RedactionAuditLog:
    """Append-only audit of redaction transforms (DAT-003)."""

    records: list[RedactionTransformRecord] = field(default_factory=list)
    requirement_id: str = DAT003_REQUIREMENT_ID

    def append(self, record: RedactionTransformRecord) -> None:
        self.records.append(record)


def redact_at_collection(
    payload: Mapping[str, Any],
    *,
    actor_id: str,
    stage: str = "near_collection",
    secret_fields: Sequence[str] | None = None,
    secret_values: Sequence[str] | None = None,
    audit_log: RedactionAuditLog | None = None,
    transform_id: str | None = None,
    now: datetime | None = None,
) -> tuple[PrivacyTransformResult, RedactionTransformRecord]:
    """DAT-003: redact near collection and emit an auditable transform record."""
    result = redact_payload(
        payload,
        secret_fields=secret_fields,
        secret_values=secret_values,
    )
    redacted_digest = content_digest(result.payload)
    record = RedactionTransformRecord(
        transform_id=(transform_id or f"redact-{result.retained_digest[:12]}").strip(),
        stage=stage,
        original_digest=result.retained_digest,
        redacted_digest=redacted_digest,
        redacted_paths=tuple(result.redacted_paths),
        actor_id=actor_id,
        recorded_at=now or datetime.now(timezone.utc),
    )
    if audit_log is not None:
        audit_log.append(record)
    return result, record


def require_auditable_redaction(
    record: RedactionTransformRecord | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """DAT-003: fail closed when redaction lacks an auditable transform record."""
    if record is None:
        raise DataGovernanceError(
            "DAT-003 requires an auditable redaction transform record",
            reason="missing_transform_record",
            requirement_id=DAT003_REQUIREMENT_ID,
        )
    parsed = (
        record
        if isinstance(record, RedactionTransformRecord)
        else RedactionTransformRecord(
            transform_id=str(record.get("transform_id", "")),
            stage=str(record.get("stage", "")),
            original_digest=str(record.get("original_digest", "")),
            redacted_digest=str(record.get("redacted_digest", "")),
            redacted_paths=tuple(str(p) for p in (record.get("redacted_paths") or ())),
            actor_id=str(record.get("actor_id", "")),
            recorded_at=(
                record["recorded_at"]
                if isinstance(record.get("recorded_at"), datetime)
                else datetime.fromisoformat(
                    str(record.get("recorded_at", "")).replace("Z", "+00:00")
                )
            ),
        )
    )
    return {
        "requirement_id": DAT003_REQUIREMENT_ID,
        "transform_id": parsed.transform_id,
        "stage": parsed.stage,
        "original_digest": parsed.original_digest,
        "redacted_digest": parsed.redacted_digest,
        "redacted_path_count": len(parsed.redacted_paths),
        "actor_id": parsed.actor_id,
        "qualified": False,
    }


def detect_and_remove_secrets(
    material: Mapping[str, Any],
    *,
    known_secrets: Sequence[str] | None = None,
    secret_fields: Sequence[str] | None = None,
) -> PrivacyTransformResult:
    """DAT-007: detect and remove secrets from logs/prompts/artifacts/reports."""
    return redact_payload(
        material,
        secret_fields=secret_fields,
        secret_values=known_secrets,
    )


def refuse_secrets_in_report_material(
    material: Any,
    *,
    secrets: Sequence[str],
) -> dict[str, Any]:
    """DAT-007: fail closed when secret strings remain in report-facing material."""
    if not secrets:
        raise DataGovernanceError(
            "DAT-007 refuse_secrets_in_report_material requires seeded secrets "
            "to check against",
            reason="missing_seed_secrets",
            requirement_id=DAT007_REQUIREMENT_ID,
        )
    try:
        assert_secrets_absent(material, secrets)
    except AssertionError as exc:
        raise DataGovernanceError(
            "DAT-007 secrets must be removed from logs, prompts, artifacts, "
            "and reports unless explicitly required and protected",
            reason="secret_leakage",
            requirement_id=DAT007_REQUIREMENT_ID,
        ) from exc
    return {
        "requirement_id": DAT007_REQUIREMENT_ID,
        "secrets_absent": True,
        "checked_secret_count": len([s for s in secrets if s]),
        "qualified": False,
    }


def require_secrets_scrubbed(
    material: Mapping[str, Any],
    *,
    known_secrets: Sequence[str],
) -> dict[str, Any]:
    """DAT-007: scrub then verify secrets are absent (fail closed)."""
    result = detect_and_remove_secrets(material, known_secrets=known_secrets)
    refuse_secrets_in_report_material(
        result.report_safe_dict(),
        secrets=known_secrets,
    )
    return {
        "requirement_id": DAT007_REQUIREMENT_ID,
        "transform": result.transform,
        "redacted_paths": list(result.redacted_paths),
        "retained_digest": result.retained_digest,
        "qualified": False,
    }
