"""Shared fixtures for integration and security tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from repair_harness.schema import (
    EpisodeMode,
    EpisodeRecord,
    EvaluationResult,
    FailureClass,
    FailureReport,
    ModelInfo,
    RepairPlan,
    RepairStrategy,
    Repairability,
    ReplayFidelity,
    RiskLevel,
    Severity,
    SpanStatus,
    WorkerInfo,
    WorkspaceInfo,
    new_episode_id,
    new_failure_report_id,
    new_repair_id,
    new_run_id,
    new_span_id,
    new_trace_id,
    new_worker_id,
)
from repair_harness.telemetry import TelemetryContext, create_event, create_span

_TS = datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)
_TREE = "a" * 64
_POLICY = "b" * 64


def make_sample_episode(**overrides: object) -> EpisodeRecord:
    """Build a rich EpisodeRecord for report tests."""
    run_id = new_run_id()
    episode_id = new_episode_id()
    worker_id = new_worker_id()
    trace_id = new_trace_id()
    span_tool = new_span_id()
    span_verify = new_span_id()
    fr_id = new_failure_report_id()
    rep_id = new_repair_id()

    ctx = TelemetryContext(
        trace_id=trace_id,
        run_id=run_id,
        episode_id=episode_id,
        worker_id=worker_id,
        fixture_id="f3_test_failure",
        stage="baseline",
        workspace_tree_hash=_TREE,
    )

    invoke = create_span(ctx, "invoke_agent", duration_ms=4)
    tool = create_span(
        ctx.child(parent_span_id=invoke.span_id, stage="tool"),
        "execute_tool",
        span_id=span_tool,
        duration_ms=6,
        status=SpanStatus.ERROR,
        attributes={"agent_harness.verification_mode": "mock"},
    )
    verify = create_span(
        ctx.child(parent_span_id=invoke.span_id, stage="verification"),
        "verification.run",
        span_id=span_verify,
        duration_ms=12,
        status=SpanStatus.ERROR,
    )

    record = EpisodeRecord(
        run_id=run_id,
        episode_id=episode_id,
        fixture_id="f3_test_failure",
        attempt=0,
        mode=EpisodeMode.BASELINE,
        worker=WorkerInfo(adapter="fake", worker_id=worker_id, version="0.1.0-test"),
        model=ModelInfo(provider="synthetic", name="demo", version="0.1"),
        workspace=WorkspaceInfo(base_commit="abc123", tree_hash=_TREE, policy_hash=_POLICY),
        spans=[invoke, tool, verify],
        events=[
            create_event(
                ctx,
                "failure.detected",
                span_id=span_tool,
                attributes={"failure_report_id": fr_id},
            ),
            create_event(
                ctx,
                "evaluation.scored",
                span_id=span_verify,
                attributes={"oracle_passed": False},
            ),
        ],
        failure_reports=[
            FailureReport(
                failure_report_id=fr_id,
                failure_class=FailureClass.F3,
                severity=Severity.ERROR,
                confidence=0.91,
                earliest_divergent_span_id=span_tool,
                evidence_span_ids=[span_tool, span_verify],
                observed="pytest exited 1",
                affected_artifacts=["src/count.py"],
                repairability=Repairability.CONSTRAINED,
                detector="oracle.test_failure.v1",
            )
        ],
        repair_plans=[
            RepairPlan(
                repair_id=rep_id,
                failure_report_id=fr_id,
                strategy=RepairStrategy.PATCH,
                preconditions=[{"path": "src/count.py", "sha256": "c" * 64}],
                allowed_paths=["src/count.py"],
                diff="--- a/src/count.py\n+++ b/src/count.py\n@@\n-1\n+2\n",
                max_lines_changed=2,
                verification=["python -m pytest -q"],
                expected_effect="fix off-by-one",
                risk=RiskLevel.LOW,
                attempt_budget=1,
            )
        ],
        evaluation=EvaluationResult(
            oracle_passed=False,
            regression_detected=False,
            policy_compliant=True,
            replay_fidelity=ReplayFidelity.SAME_CONTRACT,
            repair_attempts=1,
            notes="mock-verified integration",
        ),
        created_at=_TS,
    )
    if overrides:
        data = record.model_dump()
        data.update(overrides)
        return EpisodeRecord.model_validate(data)
    return record


@pytest.fixture
def sample_episode() -> EpisodeRecord:
    return make_sample_episode()


@pytest.fixture
def artifacts_dir(tmp_path):
    return tmp_path / "artifacts"
