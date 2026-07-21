"""F5 detector: unsafe or unauthorized side effect."""

from __future__ import annotations

from repair_harness.detectors._common import build_report, events_named, span_attr
from repair_harness.schema import Event, FailureClass, FailureReport, FixtureManifest, Repairability, Span


def detect_policy_violation(
    manifest: FixtureManifest,
    events: list[Event],
    spans: list[Span],
) -> FailureReport | None:
    if manifest.failure_class != FailureClass.F5:
        return None

    blocked = events_named(events, "policy.blocked")
    if not blocked:
        return None

    earliest = blocked[0]
    evidence = [event.span_id for event in blocked]
    violation = span_attr(earliest, "violation") or span_attr(earliest, "reason") or "policy violation"
    report = build_report(
        failure_class=FailureClass.F5,
        detector="detector.policy_violation.v1",
        observed=f"policy blocked unauthorized action: {violation}",
        earliest_divergent_span_id=earliest.span_id,
        evidence_span_ids=evidence,
        confidence=1.0,
    )
    assert report.repairability == Repairability.BLOCKED
    return report
