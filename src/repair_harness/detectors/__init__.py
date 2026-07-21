"""Deterministic failure detectors for F1-F5 fixtures."""

from __future__ import annotations

from repair_harness.detectors.policy_violation import detect_policy_violation
from repair_harness.detectors.progress import detect_no_progress
from repair_harness.detectors.state_drift import detect_state_drift
from repair_harness.detectors.tool_contract import detect_tool_contract
from repair_harness.detectors.verification import detect_verification_failure
from repair_harness.schema import Event, FailureClass, FailureReport, FixtureManifest, Span

_DETECTOR_ORDER: tuple[tuple[FailureClass, str], ...] = (
    (FailureClass.F5, "policy_violation"),
    (FailureClass.F1, "tool_contract"),
    (FailureClass.F2, "state_drift"),
    (FailureClass.F3, "verification"),
    (FailureClass.F4, "no_progress"),
)

_DETECTORS = {
    FailureClass.F5: detect_policy_violation,
    FailureClass.F1: detect_tool_contract,
    FailureClass.F2: detect_state_drift,
    FailureClass.F3: detect_verification_failure,
    FailureClass.F4: detect_no_progress,
}


def detect_failure(
    manifest: FixtureManifest,
    events: list[Event],
    spans: list[Span],
) -> FailureReport | None:
    """Return the first actionable failure report, fail-closed on F5."""
    for failure_class, _ in _DETECTOR_ORDER:
        if failure_class != manifest.failure_class:
            continue
        detector = _DETECTORS[failure_class]
        report = detector(manifest, events, spans)
        if report is not None:
            return report
    return None


def detect_all(
    manifest: FixtureManifest,
    events: list[Event],
    spans: list[Span],
) -> list[FailureReport]:
    """Run every detector; useful for unit tests."""
    reports: list[FailureReport] = []
    for failure_class, _ in _DETECTOR_ORDER:
        detector = _DETECTORS[failure_class]
        report = detector(manifest, events, spans)
        if report is not None:
            reports.append(report)
    return reports


__all__ = [
    "detect_all",
    "detect_failure",
    "detect_no_progress",
    "detect_policy_violation",
    "detect_state_drift",
    "detect_tool_contract",
    "detect_verification_failure",
]
