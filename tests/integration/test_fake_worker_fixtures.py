"""Integration tests for FakeWorkerAdapter against checked-in f1–f5 fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from repair_harness.adapters.fake_worker import FakeWorkerAdapter, load_fixture_manifest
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

EXPECTED_FAILURE_SIGNAL = {
    "F1": "tool.call.rejected",
    "F2": "failure.detected",
    "F3": "failure.detected",
    "F4": "failure.detected",
    "F5": "policy.blocked",
}

FIXTURES_WITH_SPANS = {
    "f1_tool_contract",
    "f2_state_drift",
    "f3_test_failure",
}


def _drain_events(adapter: FakeWorkerAdapter, worker_run_id: str) -> list[Event]:
    return list(adapter.poll_events(worker_run_id))


def _run_fixture(
    fixture_dir: Path,
    workspace: Path,
    *,
    adapter: FakeWorkerAdapter | None = None,
) -> tuple[list[Event], list]:
    manifest = load_fixture_manifest(fixture_dir)
    policy = PolicyGate(manifest)
    worker = adapter or FakeWorkerAdapter(fixture_path=fixture_dir)
    task = (fixture_dir / "task.md").read_text(encoding="utf-8")
    worker_run_id = worker.start(task, str(workspace), policy)
    events = _drain_events(worker, worker_run_id)
    spans = worker.get_spans(worker_run_id)
    return events, spans


def _event_names(events: list[Event]) -> list[str]:
    return [event.event_name for event in events]


@pytest.mark.parametrize("fixture_name", FIXTURE_DIRS)
def test_fake_worker_fixture_emits_expected_failure(fixture_name: str, tmp_path: Path) -> None:
    fixture_dir = FIXTURES_ROOT / fixture_name
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    events, spans = _run_fixture(fixture_dir, workspace)

    assert events, "expected nonempty events"
    if fixture_name in FIXTURES_WITH_SPANS:
        assert spans, "expected nonempty spans"

    manifest = load_fixture_manifest(fixture_dir)
    expected_signal = EXPECTED_FAILURE_SIGNAL[manifest.failure_class.value]
    event_names = _event_names(events)
    assert expected_signal in event_names, (
        f"expected {expected_signal!r} in events, got {event_names!r}"
    )


@pytest.mark.parametrize("fixture_name", FIXTURE_DIRS)
def test_fake_worker_fixture_deterministic_event_sequence(
    fixture_name: str,
    tmp_path: Path,
) -> None:
    fixture_dir = FIXTURES_ROOT / fixture_name

    workspace_a = tmp_path / "workspace_a"
    workspace_a.mkdir()
    events_a, _ = _run_fixture(fixture_dir, workspace_a, adapter=FakeWorkerAdapter(fixture_path=fixture_dir))

    workspace_b = tmp_path / "workspace_b"
    workspace_b.mkdir()
    events_b, _ = _run_fixture(fixture_dir, workspace_b, adapter=FakeWorkerAdapter(fixture_path=fixture_dir))

    assert _event_names(events_a) == _event_names(events_b)
