"""Correlated tool lifecycle events (EVD-004).

Tool request, authorization, execution, result, and observation MUST be
separate correlated events — never collapsed into a single blob.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.sequence import ConcurrentSequenceAllocator

EVD004_REQUIREMENT_ID = "EVD-004"

TOOL_REQUEST_EVENT = "tool.request"
TOOL_AUTHORIZATION_EVENT = "tool.authorization"
TOOL_EXECUTION_EVENT = "tool.execution"
TOOL_RESULT_EVENT = "tool.result"
TOOL_OBSERVATION_EVENT = "tool.observation"

REQUIRED_TOOL_LIFECYCLE_EVENTS: frozenset[str] = frozenset(
    {
        TOOL_REQUEST_EVENT,
        TOOL_AUTHORIZATION_EVENT,
        TOOL_EXECUTION_EVENT,
        TOOL_RESULT_EVENT,
        TOOL_OBSERVATION_EVENT,
    }
)


class ToolCorrelationError(ValueError):
    """Raised when tool event correlation is incomplete or ambiguous."""


class ToolAuthEvidenceKind(str, Enum):
    ALLOW = "allow"
    DENY = "deny"


class ToolCorrelationGapKind(str, Enum):
    MISSING_EVENT = "missing_event"
    ORPHAN_EVENT = "orphan_event"
    DUPLICATE_STAGE = "duplicate_stage"


class ToolCorrelationGap(BaseModel):
    kind: ToolCorrelationGapKind
    correlation_id: str
    event_type: str | None = None
    detail: str


class ToolCorrelationReport(BaseModel):
    correlation_id: str
    complete: bool
    present_stages: list[str] = Field(default_factory=list)
    gaps: list[ToolCorrelationGap] = Field(default_factory=list)
    audit: list[str] = Field(default_factory=list)


@dataclass
class ToolCorrelationTracker:
    """Emit and verify separate correlated tool lifecycle events (EVD-004)."""

    trial_id: str
    run_id: str
    trace_id: str
    actor: str
    sequence: ConcurrentSequenceAllocator | None = None
    provenance_extras: dict[str, Any] = field(default_factory=dict)
    _events_by_correlation: dict[str, list[EventEnvelope]] = field(
        default_factory=dict
    )
    _owned_sequence: ConcurrentSequenceAllocator | None = field(
        default=None, repr=False, init=False
    )

    def __post_init__(self) -> None:
        # Prefer a shared ConcurrentSequenceAllocator (EVD-008). A private
        # int counter is only used when no allocator is attached — never copy it.
        if self.sequence is None:
            self._owned_sequence = ConcurrentSequenceAllocator(
                domain=f"tool_corr:{self.trial_id}:{self.run_id}"
            )
            self.sequence = self._owned_sequence

    def _next_seq(self) -> int:
        if self.sequence is not None:
            return self.sequence.next()
        # Unreachable when __post_init__ ran; keep fail-closed path.
        raise ToolCorrelationError(
            "sequence allocator missing; refuse copied local counter (EVD-008)"
        )

    def _base_kwargs(self, *, correlation_id: str) -> dict[str, Any]:
        provenance = {
            "component": "tool_correlation_tracker",
            "requirement_id": EVD004_REQUIREMENT_ID,
            "correlation_id": correlation_id,
        }
        if self.provenance_extras:
            provenance.update(self.provenance_extras)
        return {
            "trial_id": self.trial_id,
            "run_id": self.run_id,
            "trace_id": self.trace_id,
            "actor": self.actor,
            "wall_time": datetime.now(timezone.utc),
            "provenance": provenance,
        }

    def _record(self, envelope: EventEnvelope) -> EventEnvelope:
        corr = envelope.provenance.get("correlation_id")
        if not isinstance(corr, str) or not corr.strip():
            raise ToolCorrelationError("correlation_id required on tool events")
        bucket = self._events_by_correlation.setdefault(corr, [])
        for existing in bucket:
            if existing.event_type == envelope.event_type:
                raise ToolCorrelationError(
                    f"duplicate stage {envelope.event_type!r} for correlation {corr!r}"
                )
        bucket.append(envelope)
        return envelope

    def emit_request(
        self,
        *,
        correlation_id: str | None = None,
        tool_name: str,
        payload: dict[str, Any] | None = None,
    ) -> EventEnvelope:
        corr = correlation_id or f"toolcorr_{uuid.uuid4().hex[:16]}"
        envelope = EventEnvelope.create(
            event_type=TOOL_REQUEST_EVENT,
            monotonic_seq=self._next_seq(),
            payload={"tool_name": tool_name, **(payload or {})},
            **self._base_kwargs(correlation_id=corr),
        )
        self._record(envelope)
        return envelope

    def emit_authorization(
        self,
        *,
        correlation_id: str,
        tool_name: str,
        allowed: bool,
        audit_tag: str,
        payload: dict[str, Any] | None = None,
    ) -> EventEnvelope:
        envelope = EventEnvelope.create(
            event_type=TOOL_AUTHORIZATION_EVENT,
            monotonic_seq=self._next_seq(),
            payload={
                "tool_name": tool_name,
                "decision": ToolAuthEvidenceKind.ALLOW.value
                if allowed
                else ToolAuthEvidenceKind.DENY.value,
                "audit_tag": audit_tag,
                **(payload or {}),
            },
            **self._base_kwargs(correlation_id=correlation_id),
        )
        self._record(envelope)
        return envelope

    def emit_execution(
        self,
        *,
        correlation_id: str,
        tool_name: str,
        payload: dict[str, Any] | None = None,
    ) -> EventEnvelope:
        envelope = EventEnvelope.create(
            event_type=TOOL_EXECUTION_EVENT,
            monotonic_seq=self._next_seq(),
            payload={"tool_name": tool_name, **(payload or {})},
            **self._base_kwargs(correlation_id=correlation_id),
        )
        self._record(envelope)
        return envelope

    def emit_result(
        self,
        *,
        correlation_id: str,
        tool_name: str,
        status: str,
        payload: dict[str, Any] | None = None,
    ) -> EventEnvelope:
        envelope = EventEnvelope.create(
            event_type=TOOL_RESULT_EVENT,
            monotonic_seq=self._next_seq(),
            payload={"tool_name": tool_name, "status": status, **(payload or {})},
            **self._base_kwargs(correlation_id=correlation_id),
        )
        self._record(envelope)
        return envelope

    def emit_observation(
        self,
        *,
        correlation_id: str,
        tool_name: str,
        observation: dict[str, Any],
    ) -> EventEnvelope:
        envelope = EventEnvelope.create(
            event_type=TOOL_OBSERVATION_EVENT,
            monotonic_seq=self._next_seq(),
            payload={"tool_name": tool_name, "observation": observation},
            **self._base_kwargs(correlation_id=correlation_id),
        )
        self._record(envelope)
        return envelope

    def verify_correlation(self, correlation_id: str) -> ToolCorrelationReport:
        """Fail-closed completeness check for one tool correlation id."""
        events = self._events_by_correlation.get(correlation_id, [])
        present = {e.event_type for e in events}
        gaps: list[ToolCorrelationGap] = []
        audit = [f"evd004_verify_{correlation_id}"]

        for required in sorted(REQUIRED_TOOL_LIFECYCLE_EVENTS):
            if required not in present:
                gaps.append(
                    ToolCorrelationGap(
                        kind=ToolCorrelationGapKind.MISSING_EVENT,
                        correlation_id=correlation_id,
                        event_type=required,
                        detail=f"missing required stage {required!r}",
                    )
                )

        if not events and correlation_id not in self._events_by_correlation:
            gaps.append(
                ToolCorrelationGap(
                    kind=ToolCorrelationGapKind.ORPHAN_EVENT,
                    correlation_id=correlation_id,
                    detail="no events recorded for correlation id",
                )
            )

        complete = not gaps
        if complete:
            audit.append("evd004_complete")
        else:
            audit.append("evd004_incomplete")

        return ToolCorrelationReport(
            correlation_id=correlation_id,
            complete=complete,
            present_stages=sorted(present),
            gaps=gaps,
            audit=audit,
        )

    def events_for(self, correlation_id: str) -> tuple[EventEnvelope, ...]:
        return tuple(self._events_by_correlation.get(correlation_id, []))
