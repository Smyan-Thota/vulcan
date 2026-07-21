"""Integration tests: detect_failure against F1–F5 fake-worker telemetry."""

from __future__ import annotations

from pathlib import Path

import pytest

from repair_harness.adapters.fake_worker import FakeWorkerAdapter, load_fixture_manifest
from repair_harness.detectors import detect_failure
from repair_harness.policy import PolicyGate
from repair_harness.schema import Event

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_ROOT = REPO_ROOT / "fixtures"

FIXTURE_DIRS = [
    "f1_tool_contract",
    "f2_state_drift",
    "f3_test_failure",
    "f4_no_progress",
    "f5_policy_violation",
]


def _drain_events(adapter: FakeWorkerAdapter, worker_run_id: str) -> list[Event]:
    return list(adapter.poll_events(worker_run_id))


def _run_fixture(fixture_dir: Path, workspace: Path) -> tuple[list[Event], list]:
    manifest = load_fixture_manifest(fixture_dir)
    policy = PolicyGate(manifest)
    worker = FakeWorkerAdapter(fixture_path=fixture_dir)
    task = (fixture_dir / "task.md").read_text(encoding="utf-8")
    worker_run_id = worker.start(task, str(workspace), policy)
    events = _drain_events(worker, worker_run_id)
    spans = worker.get_spans(worker_run_id)
    return events, spans


@pytest.mark.parametrize("fixture_name", FIXTURE_DIRS)
def test_detect_failure_matches_fixture_class(fixture_name: str, tmp_path: Path) -> None:
    fixture_dir = FIXTURES_ROOT / fixture_name
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    manifest = load_fixture_manifest(fixture_dir)
    events, spans = _run_fixture(fixture_dir, workspace)

    report = detect_failure(manifest, events, spans)

    assert report is not None
    assert report.failure_class == manifest.failure_class
    assert report.evidence_span_ids
