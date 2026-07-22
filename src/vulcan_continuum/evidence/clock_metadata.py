"""Clock source and ordering metadata for evidence events (EVD-012).

Clock source, uncertainty, skew correction, and ordering limitations MUST be
represented on evidence envelopes/events. Harness and emit paths attach this
metadata via provenance — never silently assume perfect wall-clock ordering.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

EVD012_REQUIREMENT_ID = "EVD-012"

CLOCK_PROVENANCE_KEY = "clock"


class ClockSource(str, Enum):
    """Declared origin of timestamps attached to evidence."""

    SYSTEM_UTC = "system_utc"
    MONOTONIC_RAW = "monotonic_raw"
    SYNTHETIC_STUB = "synthetic_stub"
    UNKNOWN = "unknown"


class ClockMetadata(BaseModel):
    """Clock quality and ordering limitations (EVD-012)."""

    source: ClockSource
    uncertainty_ms: float | None = Field(
        default=None,
        description="Estimated timestamp uncertainty in milliseconds; None when undeclared.",
    )
    skew_correction_ms: float | None = Field(
        default=None,
        description="Applied skew correction in milliseconds; None when not corrected.",
    )
    ordering_limitations: list[str] = Field(
        default_factory=list,
        description="Human-readable ordering caveats (e.g. cross-host skew).",
    )
    requirement_id: str = EVD012_REQUIREMENT_ID

    def to_provenance_fragment(self) -> dict[str, Any]:
        """Serialize for inclusion under provenance[CLOCK_PROVENANCE_KEY]."""
        return {
            "source": self.source.value,
            "uncertainty_ms": self.uncertainty_ms,
            "skew_correction_ms": self.skew_correction_ms,
            "ordering_limitations": list(self.ordering_limitations),
            "requirement_id": self.requirement_id,
        }


class ClockMetadataError(ValueError):
    """Raised when clock metadata is missing or invalid (fail closed)."""


_DEFAULT_ORDERING_LIMITATIONS: tuple[str, ...] = (
    "monotonic_seq is authoritative for per-trial ordering",
    "wall_time may skew across hosts without NTP discipline",
    "concurrent writers rely on shared ConcurrentSequenceAllocator (EVD-008)",
)


def default_harness_clock_metadata() -> ClockMetadata:
    """Default clock metadata for harness-emitted evidence (EVD-012 stub)."""
    return ClockMetadata(
        source=ClockSource.SYSTEM_UTC,
        uncertainty_ms=50.0,
        skew_correction_ms=0.0,
        ordering_limitations=list(_DEFAULT_ORDERING_LIMITATIONS),
    )


def merge_clock_into_provenance(
    provenance: dict[str, Any] | None,
    clock: ClockMetadata | None = None,
) -> dict[str, Any]:
    """Attach clock metadata to provenance; refuse omitting EVD-012 fields."""
    merged = dict(provenance or {})
    clock_meta = clock or default_harness_clock_metadata()
    merged[CLOCK_PROVENANCE_KEY] = clock_meta.to_provenance_fragment()
    return merged


def extract_clock_metadata(provenance: dict[str, Any]) -> ClockMetadata:
    """Parse clock metadata from envelope provenance; fail closed if absent."""
    raw = provenance.get(CLOCK_PROVENANCE_KEY)
    if not isinstance(raw, dict):
        raise ClockMetadataError(
            f"provenance missing {CLOCK_PROVENANCE_KEY!r} block (EVD-012)"
        )
    try:
        return ClockMetadata(
            source=ClockSource(str(raw.get("source", ClockSource.UNKNOWN.value))),
            uncertainty_ms=raw.get("uncertainty_ms"),
            skew_correction_ms=raw.get("skew_correction_ms"),
            ordering_limitations=[
                str(item) for item in (raw.get("ordering_limitations") or [])
            ],
            requirement_id=str(raw.get("requirement_id", EVD012_REQUIREMENT_ID)),
        )
    except (TypeError, ValueError) as exc:
        raise ClockMetadataError(
            f"invalid {CLOCK_PROVENANCE_KEY!r} provenance block (EVD-012)"
        ) from exc


def require_clock_metadata_on_envelope_provenance(provenance: dict[str, Any]) -> ClockMetadata:
    """Validate that an envelope carries EVD-012 clock metadata."""
    return extract_clock_metadata(provenance)
