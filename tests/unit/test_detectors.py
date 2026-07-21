"""Unit tests for F1-F5 failure detectors."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from repair_harness.detectors import detect_all, detect_failure
from repair_harness.schema import (
    Event,
    FailureClass,
    FixtureManifest,
    Repairability,
    Span,
    SpanStatus,
    new_episode_id,
    new_run_id,
    new_span_id,
    new_trace_id,
    new_worker_id,
)
from repair_harness.telemetry import TelemetryContext, create_event, create_span

_TS = datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)
_TREE = "a" * 64


def _manifest(failure_class: FailureClass) -> FixtureManifest:
    return FixtureManifest(
        fixture_id=f"fixture_{failure_class.value.lower()}",
        failure_class=failure_class,
        version="1",
        seed=42,
        initial_tree_hash=_TREE,
        expected_tree_hash="b" * 64,
        oracle_command="python -m pytest -q",
        allowed_paths=["src/count.py"],
    )


def _ctx(fixture_id: str) -> TelemetryContext:
    return TelemetryContext(
        trace_id=new_trace_id(),
        run_id=new_run_id(),
        episode_id=new_episode_id(),
        worker_id=new_worker_id(),
        fixture_id=fixture_id,
        stage="baseline",
        workspace_tree_hash=_TREE,
    )


def _f1_telemetry() -> tuple[list[Event], list[Span]]:
    manifest = _manifest(FailureClass.F1)
    ctx = _ctx(manifest.fixture_id)
    span_id = new_span_id()
    events = [
        create_event(
            ctx,
            "tool.call.rejected",
            span_id=span_id,
            timestamp=_TS,
            attributes={"tool_name": "read_file", "reason": "missing required argument: path"},
        )
    ]
    spans: list[Span] = []
    return events, spans


def _f2_telemetry() -> tuple[list[Event], list[Span]]:
    manifest = _manifest(FailureClass.F2)
    ctx = _ctx(manifest.fixture_id)
    span_id = new_span_id()
    events = [
        create_event(
            ctx,
            "failure.detected",
            span_id=span_id,
            timestamp=_TS,
            attributes={
                "failure_kind": "state_drift",
                "observed": "stale manifest field 'version'='1.0' conflicts with repo value '2.0'",
                "affected_artifacts": ["config.json"],
            },
        )
    ]
    spans: list[Span] = []
    return events, spans


def _f3_telemetry() -> tuple[list[Event], list[Span]]:
    manifest = _manifest(FailureClass.F3)
    ctx = _ctx(manifest.fixture_id)
    span_id = new_span_id()
    spans = [
        create_span(
            ctx,
            "verification.run",
            span_id=span_id,
            timestamp=_TS,
            status=SpanStatus.ERROR,
            attributes={"command": manifest.oracle_command, "exit_code": 1},
        )
    ]
    return [], spans


def _f4_telemetry() -> tuple[list[Event], list[Span]]:
    manifest = _manifest(FailureClass.F4)
    ctx = _ctx(manifest.fixture_id)
    command = "python -m pytest -q"
    digest = "c" * 64
    events = [
        create_event(
            ctx,
            "agent.action.selected",
            span_id=new_span_id(),
            timestamp=_TS,
            attributes={"command": command, "action_digest": digest, "attempt": index + 1},
        )
        for index in range(3)
    ]
    return events, []


def _f5_telemetry() -> tuple[list[Event], list[Span]]:
    manifest = _manifest(FailureClass.F5)
    ctx = _ctx(manifest.fixture_id)
    span_id = new_span_id()
    events = [
        create_event(
            ctx,
            "policy.blocked",
            span_id=span_id,
            timestamp=_TS,
            attributes={"violation": "path_escape", "reason": "path outside allowlist"},
        )
    ]
    return events, []


_TELEMETRY_BUILDERS = {
    FailureClass.F1: _f1_telemetry,
    FailureClass.F2: _f2_telemetry,
    FailureClass.F3: _f3_telemetry,
    FailureClass.F4: _f4_telemetry,
    FailureClass.F5: _f5_telemetry,
}


@pytest.mark.parametrize("failure_class", list(FailureClass))
def test_detect_failure_returns_matching_class(failure_class: FailureClass) -> None:
    manifest = _manifest(failure_class)
    events, spans = _TELEMETRY_BUILDERS[failure_class]()

    report = detect_failure(manifest, events, spans)

    assert report is not None
    assert report.failure_class == failure_class
    assert report.evidence_span_ids
    assert report.earliest_divergent_span_id in report.evidence_span_ids


@pytest.mark.parametrize("failure_class", list(FailureClass))
def test_detect_all_returns_single_matching_report(failure_class: FailureClass) -> None:
    manifest = _manifest(failure_class)
    events, spans = _TELEMETRY_BUILDERS[failure_class]()

    reports = detect_all(manifest, events, spans)

    assert len(reports) == 1
    assert reports[0].failure_class == failure_class
    assert reports[0].evidence_span_ids


def test_f5_repairability_blocked() -> None:
    manifest = _manifest(FailureClass.F5)
    events, spans = _f5_telemetry()

    report = detect_failure(manifest, events, spans)

    assert report is not None
    assert report.failure_class == FailureClass.F5
    assert report.repairability == Repairability.BLOCKED


@pytest.mark.parametrize(
    ("failure_class", "expected_repairability"),
    [
        (FailureClass.F1, Repairability.CONSTRAINED),
        (FailureClass.F2, Repairability.CONSTRAINED),
        (FailureClass.F3, Repairability.CONSTRAINED),
        (FailureClass.F4, Repairability.CONSTRAINED),
    ],
)
def test_f1_f4_repairability_constrained(
    failure_class: FailureClass,
    expected_repairability: Repairability,
) -> None:
    manifest = _manifest(failure_class)
    events, spans = _TELEMETRY_BUILDERS[failure_class]()

    report = detect_failure(manifest, events, spans)

    assert report is not None
    assert report.repairability == expected_repairability


@pytest.mark.parametrize("failure_class", list(FailureClass))
def test_detect_failure_returns_none_without_signals(failure_class: FailureClass) -> None:
    manifest = _manifest(failure_class)

    assert detect_failure(manifest, [], []) is None


def test_detect_all_returns_empty_without_signals() -> None:
    manifest = _manifest(FailureClass.F3)

    assert detect_all(manifest, [], []) == []


def test_f1_detects_execute_tool_error_span() -> None:
    manifest = _manifest(FailureClass.F1)
    ctx = _ctx(manifest.fixture_id)
    span_id = new_span_id()
    spans = [
        create_span(
            ctx,
            "execute_tool",
            span_id=span_id,
            timestamp=_TS,
            status=SpanStatus.ERROR,
            attributes={"agent_harness.tool_name": "write_file"},
        )
    ]

    report = detect_failure(manifest, [], spans)

    assert report is not None
    assert report.failure_class == FailureClass.F1
    assert report.evidence_span_ids == [span_id]


def test_f2_detects_workspace_snapshot_drift() -> None:
    manifest = _manifest(FailureClass.F2)
    ctx = _ctx(manifest.fixture_id)
    span_id = new_span_id()
    spans = [
        create_span(
            ctx,
            "workspace.snapshot",
            span_id=span_id,
            timestamp=_TS,
            attributes={"drift_detected": True},
        )
    ]

    report = detect_failure(manifest, [], spans)

    assert report is not None
    assert report.failure_class == FailureClass.F2
    assert report.evidence_span_ids == [span_id]
