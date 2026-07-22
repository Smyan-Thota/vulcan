"""Nondeterminism source enumeration for replay (RPL-008).

Nondeterminism sources MUST be enumerated and either controlled, measured,
or declared — not assumed away.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

RPL008_REQUIREMENT_ID = "RPL-008"


class NondeterminismSource(str, Enum):
    """Known nondeterminism sources in replay populations."""

    MODEL_SAMPLING = "model_sampling"
    PROVIDER_STATE = "provider_state"
    CLOCK = "clock"
    NETWORK = "network"
    FILESYSTEM = "filesystem"
    CONCURRENCY = "concurrency"
    EXTERNAL_RANDOM = "external_random"
    CACHE = "cache"


class NondeterminismDisposition(str, Enum):
    """How a nondeterminism source is handled."""

    CONTROLLED = "controlled"
    MEASURED = "measured"
    DECLARED = "declared"
    UNHANDLED = "unhandled"


class NondeterminismError(ValueError):
    """Raised when nondeterminism declaration invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RPL008_REQUIREMENT_ID


@dataclass(frozen=True)
class NondeterminismEntry:
    """One enumerated nondeterminism source with disposition (RPL-008)."""

    source: NondeterminismSource
    disposition: NondeterminismDisposition
    notes: tuple[str, ...] = field(default_factory=tuple)


@dataclass
class NondeterminismDeclaration:
    """Collection of enumerated nondeterminism sources for a replay run."""

    run_id: str
    entries: tuple[NondeterminismEntry, ...] = field(default_factory=tuple)
    requirement_id: str = RPL008_REQUIREMENT_ID


def require_nondeterminism_declared(
    declaration: NondeterminismDeclaration | None,
    *,
    required_sources: tuple[NondeterminismSource, ...] = (
        NondeterminismSource.MODEL_SAMPLING,
        NondeterminismSource.PROVIDER_STATE,
    ),
) -> dict[str, Any]:
    """RPL-008: fail closed when required nondeterminism sources are unhandled."""
    if declaration is None:
        raise NondeterminismError(
            "RPL-008 requires a nondeterminism declaration before semantic replay",
            reason="missing_declaration",
        )
    by_source = {e.source: e for e in declaration.entries}
    unhandled: list[str] = []
    missing: list[str] = []
    for source in required_sources:
        entry = by_source.get(source)
        if entry is None:
            missing.append(source.value)
            continue
        if entry.disposition is NondeterminismDisposition.UNHANDLED:
            unhandled.append(source.value)
    if missing:
        raise NondeterminismError(
            f"RPL-008 missing nondeterminism sources: {missing}",
            reason="missing_sources",
        )
    if unhandled:
        raise NondeterminismError(
            f"RPL-008 unhandled nondeterminism sources: {unhandled}",
            reason="unhandled_sources",
        )
    return {
        "requirement_id": RPL008_REQUIREMENT_ID,
        "run_id": declaration.run_id,
        "declared_sources": [e.source.value for e in declaration.entries],
        "dispositions": {e.source.value: e.disposition.value for e in declaration.entries},
    }


def declare_nondeterminism(
  run_id: str,
  *,
  entries: tuple[NondeterminismEntry, ...],
) -> NondeterminismDeclaration:
    """Build a nondeterminism declaration from explicit entries."""
    if not run_id.strip():
        raise NondeterminismError("run_id is required", reason="missing_run_id")
    return NondeterminismDeclaration(run_id=run_id.strip(), entries=entries)
