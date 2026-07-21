"""Shared detector helpers."""

from __future__ import annotations

from repair_harness.schema import (
    Event,
    FailureClass,
    FailureReport,
    Repairability,
    Severity,
    Span,
    failure_class_auto_repairable,
    new_failure_report_id,
)


def repairability_for(failure_class: FailureClass) -> Repairability:
    if failure_class == FailureClass.F5:
        return Repairability.BLOCKED
    if failure_class_auto_repairable(failure_class):
        return Repairability.CONSTRAINED
    return Repairability.MANUAL


def build_report(
    *,
    failure_class: FailureClass,
    detector: str,
    observed: str,
    earliest_divergent_span_id: str,
    evidence_span_ids: list[str],
    affected_artifacts: list[str] | None = None,
    severity: Severity = Severity.ERROR,
    confidence: float = 0.95,
) -> FailureReport:
    return FailureReport(
        failure_report_id=new_failure_report_id(),
        failure_class=failure_class,
        severity=severity,
        confidence=confidence,
        earliest_divergent_span_id=earliest_divergent_span_id,
        evidence_span_ids=evidence_span_ids,
        observed=observed,
        affected_artifacts=affected_artifacts or [],
        repairability=repairability_for(failure_class),
        detector=detector,
    )


def events_named(events: list[Event], name: str) -> list[Event]:
    return [event for event in events if event.event_name == name]


def spans_named(spans: list[Span], name: str) -> list[Span]:
    return [span for span in spans if span.name == name]


def span_attr(span: Span | Event, key: str) -> object | None:
    return span.attributes.get(key) or span.attributes.get(f"agent_harness.{key}")
