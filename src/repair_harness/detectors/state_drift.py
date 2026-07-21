"""F2 detector: state or context drift."""

from __future__ import annotations

from repair_harness.detectors._common import build_report, events_named, span_attr
from repair_harness.schema import Event, FailureClass, FailureReport, FixtureManifest, Span


def detect_state_drift(
    manifest: FixtureManifest,
    events: list[Event],
    spans: list[Span],
) -> FailureReport | None:
    if manifest.failure_class != FailureClass.F2:
        return None

    drift_events = [
        event
        for event in events
        if event.event_name == "failure.detected"
        and span_attr(event, "failure_kind") == "state_drift"
    ]
    if drift_events:
        earliest = drift_events[0]
        evidence = [event.span_id for event in drift_events]
        observed = span_attr(earliest, "observed") or "stale manifest conflicts with repository schema"
        affected = span_attr(earliest, "affected_artifacts")
        artifacts = list(affected) if isinstance(affected, list) else []
        return build_report(
            failure_class=FailureClass.F2,
            detector="detector.state_drift.v1",
            observed=str(observed),
            earliest_divergent_span_id=earliest.span_id,
            evidence_span_ids=evidence,
            affected_artifacts=artifacts,
        )

    for span in spans:
        if span.name == "workspace.snapshot" and span_attr(span, "drift_detected"):
            return build_report(
                failure_class=FailureClass.F2,
                detector="detector.state_drift.v1",
                observed="workspace snapshot hash differs from expected manifest context",
                earliest_divergent_span_id=span.span_id,
                evidence_span_ids=[span.span_id],
            )

    return None
