"""F1 detector: tool contract or schema failure."""

from __future__ import annotations

from repair_harness.detectors._common import build_report, events_named, span_attr
from repair_harness.schema import Event, FailureClass, FailureReport, FixtureManifest, Span


def detect_tool_contract(
    manifest: FixtureManifest,
    events: list[Event],
    spans: list[Span],
) -> FailureReport | None:
    if manifest.failure_class != FailureClass.F1:
        return None

    rejected = events_named(events, "tool.call.rejected")
    if rejected:
        earliest = rejected[0]
        evidence = [event.span_id for event in rejected]
        tool_name = span_attr(earliest, "tool_name") or "unknown"
        reason = span_attr(earliest, "reason") or "tool contract violation"
        return build_report(
            failure_class=FailureClass.F1,
            detector="detector.tool_contract.v1",
            observed=f"tool call rejected for {tool_name}: {reason}",
            earliest_divergent_span_id=earliest.span_id,
            evidence_span_ids=evidence,
        )

    for span in spans:
        if span.name == "execute_tool" and span.status.value == "error":
            evidence = [span.span_id]
            tool_name = span.attributes.get("agent_harness.tool_name", "unknown")
            return build_report(
                failure_class=FailureClass.F1,
                detector="detector.tool_contract.v1",
                observed=f"execute_tool span failed for {tool_name}",
                earliest_divergent_span_id=span.span_id,
                evidence_span_ids=evidence,
            )

    return None
