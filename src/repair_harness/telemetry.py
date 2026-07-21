"""Telemetry helpers for spans and events."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from repair_harness.schema import (
    Event,
    Span,
    SpanStatus,
    new_span_id,
    utc_now,
    validate_id,
)

OTEL_SPAN_NAMES = (
    "invoke_agent",
    "agent.turn",
    "gen_ai.chat",
    "execute_tool",
    "worker.dispatch",
    "workspace.snapshot",
    "verification.run",
    "repair.validate",
    "repair.apply",
    "replay.run",
    "report.render",
)

HARNESS_EVENT_NAMES = (
    "agent.action.selected",
    "tool.call.requested",
    "tool.call.rejected",
    "artifact.written",
    "checkpoint.created",
    "failure.detected",
    "repair.proposed",
    "repair.applied",
    "repair.rejected",
    "policy.blocked",
    "replay.started",
    "replay.finished",
    "evaluation.scored",
)

_HARNESS_ATTR_PREFIX = "agent_harness."


def harness_attribute(key: str, value: Any) -> tuple[str, Any]:
    if key.startswith(_HARNESS_ATTR_PREFIX):
        return key, value
    return f"{_HARNESS_ATTR_PREFIX}{key}", value


def merge_harness_attributes(
    attributes: dict[str, Any] | None,
    **kwargs: Any,
) -> dict[str, Any]:
    merged: dict[str, Any] = dict(attributes or {})
    for key, value in kwargs.items():
        attr_key, attr_value = harness_attribute(key, value)
        merged[attr_key] = attr_value
    return merged


@dataclass
class TelemetryContext:
    trace_id: str
    run_id: str
    episode_id: str
    worker_id: str
    fixture_id: str
    stage: str
    attempt: int = 0
    parent_span_id: str | None = None
    workspace_tree_hash: str | None = None
    _sequence_no: int = field(default=0, repr=False)

    def __post_init__(self) -> None:
        validate_id(self.trace_id, "trace")
        validate_id(self.run_id, "run")
        validate_id(self.episode_id, "ep")
        validate_id(self.worker_id, "worker")

    def next_sequence(self) -> int:
        current = self._sequence_no
        self._sequence_no += 1
        return current

    def child(self, *, stage: str | None = None, parent_span_id: str | None = None) -> TelemetryContext:
        return TelemetryContext(
            trace_id=self.trace_id,
            run_id=self.run_id,
            episode_id=self.episode_id,
            worker_id=self.worker_id,
            fixture_id=self.fixture_id,
            stage=stage or self.stage,
            attempt=self.attempt,
            parent_span_id=parent_span_id,
            workspace_tree_hash=self.workspace_tree_hash,
            _sequence_no=self._sequence_no,
        )


def _base_fields(
    ctx: TelemetryContext,
    *,
    span_id: str,
    timestamp: datetime,
    duration_ms: int | None,
    status: SpanStatus,
    input_digest: str | None = None,
    output_digest: str | None = None,
    artifact_digest: str | None = None,
) -> dict[str, Any]:
    return {
        "trace_id": ctx.trace_id,
        "span_id": span_id,
        "parent_span_id": ctx.parent_span_id,
        "run_id": ctx.run_id,
        "episode_id": ctx.episode_id,
        "worker_id": ctx.worker_id,
        "fixture_id": ctx.fixture_id,
        "stage": ctx.stage,
        "attempt": ctx.attempt,
        "sequence_no": ctx.next_sequence(),
        "timestamp": timestamp,
        "duration_ms": duration_ms,
        "status": status,
        "input_digest": input_digest,
        "output_digest": output_digest,
        "workspace_tree_hash": ctx.workspace_tree_hash,
        "artifact_digest": artifact_digest,
    }


def create_span(
    ctx: TelemetryContext,
    name: str,
    *,
    status: SpanStatus = SpanStatus.OK,
    duration_ms: int | None = None,
    timestamp: datetime | None = None,
    attributes: dict[str, Any] | None = None,
    input_digest: str | None = None,
    output_digest: str | None = None,
    artifact_digest: str | None = None,
    span_id: str | None = None,
) -> Span:
    if name not in OTEL_SPAN_NAMES:
        msg = f"unknown otel span name: {name}"
        raise ValueError(msg)
    span_identifier = span_id or new_span_id()
    ts = timestamp or utc_now()
    return Span(
        name=name,
        attributes=merge_harness_attributes(attributes, span_name=name),
        **_base_fields(
            ctx,
            span_id=span_identifier,
            timestamp=ts,
            duration_ms=duration_ms,
            status=status,
            input_digest=input_digest,
            output_digest=output_digest,
            artifact_digest=artifact_digest,
        ),
    )


def create_event(
    ctx: TelemetryContext,
    event_name: str,
    *,
    status: SpanStatus = SpanStatus.OK,
    timestamp: datetime | None = None,
    attributes: dict[str, Any] | None = None,
    error_type: str | None = None,
    input_digest: str | None = None,
    output_digest: str | None = None,
    artifact_digest: str | None = None,
    span_id: str | None = None,
) -> Event:
    if event_name not in HARNESS_EVENT_NAMES:
        msg = f"unknown harness event name: {event_name}"
        raise ValueError(msg)
    event_span_id = span_id or new_span_id()
    ts = timestamp or utc_now()
    merged = merge_harness_attributes(attributes, event_name=event_name)
    if error_type is not None:
        merged["error.type"] = error_type
    return Event(
        event_name=event_name,
        attributes=merged,
        error_type=error_type,
        **_base_fields(
            ctx,
            span_id=event_span_id,
            timestamp=ts,
            duration_ms=None,
            status=status,
            input_digest=input_digest,
            output_digest=output_digest,
            artifact_digest=artifact_digest,
        ),
    )
