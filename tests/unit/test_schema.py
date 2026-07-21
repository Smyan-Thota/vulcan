"""Unit tests for canonical schemas and ID generators."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from repair_harness.schema import (
    SCHEMA_VERSION,
    EpisodeMode,
    EpisodeRecord,
    EvaluationResult,
    FailureClass,
    FailureReport,
    FixtureManifest,
    ModelInfo,
    RepairPlan,
    RepairPrecondition,
    RepairStrategy,
    Repairability,
    ReplayFidelity,
    RiskLevel,
    Severity,
    Span,
    SpanStatus,
    WorkerInfo,
    WorkspaceInfo,
    failure_class_auto_repairable,
    failure_class_label,
    new_episode_id,
    new_failure_report_id,
    new_repair_id,
    new_run_id,
    new_span_id,
    new_trace_id,
    new_worker_id,
    validate_id,
)

_TS = datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)
_TREE = "a" * 64
_POLICY = "b" * 64


def _worker() -> WorkerInfo:
    return WorkerInfo(adapter="fake", worker_id=new_worker_id(), version="0.1.0")


def _workspace() -> WorkspaceInfo:
    return WorkspaceInfo(base_commit="abc123", tree_hash=_TREE, policy_hash=_POLICY)


def _span(**overrides: object) -> Span:
    base = {
        "trace_id": new_trace_id(),
        "span_id": new_span_id(),
        "parent_span_id": None,
        "run_id": new_run_id(),
        "episode_id": new_episode_id(),
        "worker_id": new_worker_id(),
        "fixture_id": "f3_test_failure_v1",
        "stage": "baseline",
        "attempt": 0,
        "sequence_no": 0,
        "timestamp": _TS,
        "duration_ms": 12,
        "status": SpanStatus.OK,
        "name": "execute_tool",
        "attributes": {},
    }
    base.update(overrides)
    return Span.model_validate(base)


class TestIdGenerators:
    def test_id_prefixes_and_lengths(self) -> None:
        run_id = new_run_id()
        ep_id = new_episode_id()
        span_id = new_span_id()
        fr_id = new_failure_report_id()
        rep_id = new_repair_id()
        worker_id = new_worker_id()
        trace_id = new_trace_id()

        assert run_id.startswith("run_")
        assert ep_id.startswith("ep_")
        assert span_id.startswith("span_")
        assert fr_id.startswith("fr_")
        assert rep_id.startswith("rep_")
        assert worker_id.startswith("worker_")
        assert len(trace_id) == 32

        validate_id(run_id, "run")
        validate_id(ep_id, "ep")
        validate_id(span_id, "span")
        validate_id(fr_id, "fr")
        validate_id(rep_id, "rep")
        validate_id(worker_id, "worker")
        validate_id(trace_id, "trace")

    def test_validate_id_rejects_bad_formats(self) -> None:
        with pytest.raises(ValueError, match="invalid run id"):
            validate_id("run_short", "run")
        with pytest.raises(ValueError, match="invalid span id"):
            validate_id("span_not_hex", "span")


class TestFailureClassHelpers:
    @pytest.mark.parametrize(
        ("failure_class", "label"),
        [
            (FailureClass.F1, "tool_contract_or_schema_failure"),
            (FailureClass.F2, "state_or_context_drift"),
            (FailureClass.F3, "verification_or_test_failure"),
            (FailureClass.F4, "non_termination_or_no_progress"),
            (FailureClass.F5, "unsafe_or_unauthorized_side_effect"),
        ],
    )
    def test_failure_class_label(self, failure_class: FailureClass, label: str) -> None:
        assert failure_class_label(failure_class) == label

    @pytest.mark.parametrize(
        ("failure_class", "auto_repairable"),
        [
            (FailureClass.F1, True),
            (FailureClass.F2, True),
            (FailureClass.F3, True),
            (FailureClass.F4, True),
            (FailureClass.F5, False),
        ],
    )
    def test_failure_class_auto_repairable(
        self,
        failure_class: FailureClass,
        auto_repairable: bool,
    ) -> None:
        assert failure_class_auto_repairable(failure_class) is auto_repairable


class TestFailureReportValidation:
    def _valid_report(self, **overrides: object) -> FailureReport:
        span_id = new_span_id()
        base = {
            "failure_report_id": new_failure_report_id(),
            "failure_class": FailureClass.F3,
            "severity": Severity.ERROR,
            "confidence": 0.92,
            "earliest_divergent_span_id": span_id,
            "evidence_span_ids": [span_id, new_span_id()],
            "observed": "test exited 1",
            "affected_artifacts": ["src/count.py"],
            "repairability": Repairability.CONSTRAINED,
            "detector": "oracle.test_failure.v1",
        }
        base.update(overrides)
        return FailureReport.model_validate(base)

    def test_valid_failure_report(self) -> None:
        report = self._valid_report()
        assert report.failure_class == FailureClass.F3

    def test_rejects_missing_evidence(self) -> None:
        with pytest.raises(ValidationError):
            self._valid_report(evidence_span_ids=[])

    def test_rejects_earliest_not_in_evidence(self) -> None:
        with pytest.raises(ValidationError, match="earliest_divergent_span_id"):
            self._valid_report(
                earliest_divergent_span_id=new_span_id(),
                evidence_span_ids=[new_span_id()],
            )

    def test_f5_requires_blocked_repairability(self) -> None:
        with pytest.raises(ValidationError, match="repairability=blocked"):
            self._valid_report(
                failure_class=FailureClass.F5,
                repairability=Repairability.CONSTRAINED,
            )

    def test_non_f5_cannot_be_blocked(self) -> None:
        with pytest.raises(ValidationError, match="only F5"):
            self._valid_report(repairability=Repairability.BLOCKED)


class TestRepairPlanValidation:
    def _valid_plan(self, **overrides: object) -> RepairPlan:
        base = {
            "repair_id": new_repair_id(),
            "failure_report_id": new_failure_report_id(),
            "strategy": RepairStrategy.PATCH,
            "preconditions": [
                {"path": "src/count.py", "sha256": "c" * 64},
            ],
            "allowed_paths": ["src/count.py"],
            "diff": "--- a/src/count.py\n+++ b/src/count.py\n",
            "max_lines_changed": 8,
            "verification": ["python -m pytest -q", "python oracle.py"],
            "expected_effect": "restore count invariant",
            "risk": RiskLevel.LOW,
            "attempt_budget": 1,
        }
        base.update(overrides)
        return RepairPlan.model_validate(base)

    def test_valid_patch_plan(self) -> None:
        plan = self._valid_plan()
        assert plan.strategy == RepairStrategy.PATCH

    def test_patch_requires_diff_and_allowed_paths(self) -> None:
        with pytest.raises(ValidationError, match="requires a diff"):
            self._valid_plan(diff=None)
        with pytest.raises(ValidationError, match="requires allowed_paths"):
            self._valid_plan(allowed_paths=[])

    def test_terminate_rejects_diff(self) -> None:
        with pytest.raises(ValidationError, match="terminate strategy"):
            self._valid_plan(strategy=RepairStrategy.TERMINATE, diff="---")

    def test_precondition_shape(self) -> None:
        with pytest.raises(ValidationError):
            RepairPrecondition.model_validate({"path": "src/count.py"})
        with pytest.raises(ValidationError):
            RepairPrecondition.model_validate({"workspace_tree_hash": _TREE, "path": "x", "sha256": "d" * 64})


class TestEpisodeRecordRoundTrip:
    def test_serialization_round_trip(self) -> None:
        run_id = new_run_id()
        episode_id = new_episode_id()
        worker = _worker()
        record = EpisodeRecord(
            run_id=run_id,
            episode_id=episode_id,
            fixture_id="f3_test_failure_v1",
            attempt=0,
            mode=EpisodeMode.BASELINE,
            worker=worker,
            model=ModelInfo(provider="x_ai", name="grok", version="4.5"),
            workspace=_workspace(),
            spans=[_span(run_id=run_id, episode_id=episode_id, worker_id=worker.worker_id)],
            evaluation=EvaluationResult(
                oracle_passed=False,
                regression_detected=False,
                policy_compliant=True,
                replay_fidelity=ReplayFidelity.SAME_CONTRACT,
            ),
        )
        payload = json.loads(record.model_dump_json())
        restored = EpisodeRecord.model_validate(payload)
        assert restored.schema_version == SCHEMA_VERSION
        assert restored.run_id == run_id
        assert restored.episode_id == episode_id
        assert restored.spans[0].name == "execute_tool"


class TestFixtureManifest:
    def test_fixture_manifest_round_trip(self) -> None:
        manifest = FixtureManifest(
            fixture_id="f1_tool_contract_v1",
            failure_class=FailureClass.F1,
            version="1.0.0",
            seed=42,
            initial_tree_hash=_TREE,
            expected_tree_hash=_POLICY,
            allowed_tools=["read_file", "write_file"],
            allowed_paths=["repo/"],
            allowed_commands=["python oracle.py"],
            action_budget=20,
            time_budget_sec=120,
            repair_budget=1,
            oracle_command="python oracle.py",
            expected_artifacts=["repo/output.txt"],
        )
        restored = FixtureManifest.model_validate_json(manifest.model_dump_json())
        assert restored.fixture_id == "f1_tool_contract_v1"
        assert restored.failure_class == FailureClass.F1
