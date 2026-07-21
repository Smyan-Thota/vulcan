"""F3 detector: verification or test failure."""

from __future__ import annotations

from repair_harness.detectors._common import build_report, events_named, span_attr, spans_named
from repair_harness.schema import Event, FailureClass, FailureReport, FixtureManifest, Span, SpanStatus


def detect_verification_failure(
    manifest: FixtureManifest,
    events: list[Event],
    spans: list[Span],
) -> FailureReport | None:
    if manifest.failure_class != FailureClass.F3:
        return None

    failed_spans = [
        span for span in spans_named(spans, "verification.run") if span.status == SpanStatus.ERROR
    ]
    if failed_spans:
        earliest = failed_spans[0]
        evidence = [span.span_id for span in failed_spans]
        command = span_attr(earliest, "command") or manifest.oracle_command
        exit_code = span_attr(earliest, "exit_code")
        observed = f"verification command failed: {command} (exit={exit_code})"
        affected = span_attr(earliest, "affected_artifacts")
        artifacts = list(affected) if isinstance(affected, list) else list(manifest.allowed_paths)
        return build_report(
            failure_class=FailureClass.F3,
            detector="detector.verification.v1",
            observed=observed,
            earliest_divergent_span_id=earliest.span_id,
            evidence_span_ids=evidence,
            affected_artifacts=artifacts,
        )

    detected = events_named(events, "failure.detected")
    for event in detected:
        if span_attr(event, "failure_kind") == "verification":
            return build_report(
                failure_class=FailureClass.F3,
                detector="detector.verification.v1",
                observed=str(span_attr(event, "observed") or "verification failed"),
                earliest_divergent_span_id=event.span_id,
                evidence_span_ids=[event.span_id],
                affected_artifacts=list(manifest.allowed_paths),
            )

    return None
