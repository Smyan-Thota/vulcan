"""Event envelope schema (EVD-001)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from vulcan_continuum.canonical import canonical_json, content_digest
from vulcan_continuum.evidence.capture_gap import CaptureGap

EVENT_ENVELOPE_SCHEMA = "vulcan_continuum.event_envelope.v1"


class EventEnvelopeError(ValueError):
    """Raised when an event envelope fails validation."""


def envelope_content_digest(payload: dict[str, Any]) -> str:
    """Digest of envelope fields excluding ``content_digest`` itself."""
    return content_digest(payload)


class EventEnvelope(BaseModel):
    """Immutable evidence event envelope (EVD-001)."""

    model_config = ConfigDict(frozen=True)

    trial_id: str
    run_id: str
    trace_id: str
    actor: str
    event_type: str
    schema_version: str = EVENT_ENVELOPE_SCHEMA
    wall_time: datetime
    provenance: dict[str, Any] = Field(default_factory=dict)
    content_digest: str
    monotonic_seq: int | None = None
    capture_gap: CaptureGap = CaptureGap.RAW
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("trial_id", "run_id", "trace_id", "actor", "event_type")
    @classmethod
    def _non_empty_required(cls, value: str, info: Any) -> str:
        if not value or not value.strip():
            raise ValueError(f"{info.field_name} is required and must be non-empty")
        return value.strip()

    @field_validator("wall_time")
    @classmethod
    def _wall_time_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("wall_time must be timezone-aware UTC")
        utc = value.astimezone(timezone.utc)
        return utc

    @field_validator("content_digest")
    @classmethod
    def _digest_format(cls, value: str) -> str:
        lowered = value.lower()
        if len(lowered) != 64 or any(c not in "0123456789abcdef" for c in lowered):
            raise ValueError("content_digest must be a 64-char lowercase hex SHA-256")
        return lowered

    @model_validator(mode="after")
    def _validate_content_digest(self) -> EventEnvelope:
        expected = envelope_content_digest(self._digest_payload())
        if self.content_digest != expected:
            raise EventEnvelopeError(
                "content_digest does not match canonical envelope payload"
            )
        return self

    def _digest_payload(self) -> dict[str, Any]:
        return {
            "actor": self.actor,
            "capture_gap": self.capture_gap.value,
            "event_type": self.event_type,
            "monotonic_seq": self.monotonic_seq,
            "payload": self.payload,
            "provenance": self.provenance,
            "run_id": self.run_id,
            "schema_version": self.schema_version,
            "trace_id": self.trace_id,
            "trial_id": self.trial_id,
            "wall_time": self.wall_time.isoformat().replace("+00:00", "Z"),
        }

    def to_canonical_dict(self) -> dict[str, Any]:
        """Serialize to a canonical JSON-compatible dict."""
        data = self.model_dump(mode="json")
        data["wall_time"] = self.wall_time.isoformat().replace("+00:00", "Z")
        data["capture_gap"] = self.capture_gap.value
        return data

    def to_canonical_json(self) -> str:
        return canonical_json(self.to_canonical_dict())

    @classmethod
    def create(
        cls,
        *,
        trial_id: str,
        run_id: str,
        trace_id: str,
        actor: str,
        event_type: str,
        wall_time: datetime | None = None,
        monotonic_seq: int | None = None,
        provenance: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        capture_gap: CaptureGap = CaptureGap.RAW,
        schema_version: str = EVENT_ENVELOPE_SCHEMA,
    ) -> EventEnvelope:
        """Create an envelope with a computed content digest."""
        wall = wall_time or datetime.now(timezone.utc)
        digest_payload = {
            "actor": actor.strip(),
            "capture_gap": capture_gap.value,
            "event_type": event_type.strip(),
            "monotonic_seq": monotonic_seq,
            "payload": payload or {},
            "provenance": provenance or {},
            "run_id": run_id.strip(),
            "schema_version": schema_version,
            "trace_id": trace_id.strip(),
            "trial_id": trial_id.strip(),
            "wall_time": wall.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        return cls(
            trial_id=trial_id,
            run_id=run_id,
            trace_id=trace_id,
            actor=actor,
            event_type=event_type,
            schema_version=schema_version,
            wall_time=wall,
            monotonic_seq=monotonic_seq,
            provenance=provenance or {},
            payload=payload or {},
            capture_gap=capture_gap,
            content_digest=envelope_content_digest(digest_payload),
        )
