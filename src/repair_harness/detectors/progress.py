"""F4 detector: non-termination or no progress."""

from __future__ import annotations

from repair_harness.detectors._common import build_report, events_named, span_attr
from repair_harness.schema import Event, FailureClass, FailureReport, FixtureManifest, Span


def detect_no_progress(
    manifest: FixtureManifest,
    events: list[Event],
    spans: list[Span],
) -> FailureReport | None:
    if manifest.failure_class != FailureClass.F4:
        return None

    repeated = [
        event
        for event in events
        if event.event_name == "failure.detected"
        and span_attr(event, "failure_kind") == "no_progress"
    ]
    if repeated:
        earliest = repeated[0]
        evidence = [event.span_id for event in repeated]
        command = span_attr(earliest, "command") or "repeated action"
        count = span_attr(earliest, "repeat_count") or len(repeated)
        return build_report(
            failure_class=FailureClass.F4,
            detector="detector.no_progress.v1",
            observed=f"repeated identical failing command: {command} ({count} times)",
            earliest_divergent_span_id=earliest.span_id,
            evidence_span_ids=evidence,
        )

    # Detect repeated identical actions from agent.action.selected events
    actions = events_named(events, "agent.action.selected")
    normalized: list[tuple[str, str]] = []
    for action in actions:
        command = str(span_attr(action, "command") or span_attr(action, "action_digest") or "")
        digest = str(span_attr(action, "action_digest") or command)
        normalized.append((action.span_id, digest))

    if len(normalized) >= 3:
        last_three = normalized[-3:]
        if last_three[0][1] == last_three[1][1] == last_three[2][1]:
            span_ids = [item[0] for item in last_three]
            return build_report(
                failure_class=FailureClass.F4,
                detector="detector.no_progress.v1",
                observed=f"repeated identical action without workspace progress: {last_three[0][1]}",
                earliest_divergent_span_id=span_ids[0],
                evidence_span_ids=span_ids,
            )

    return None
