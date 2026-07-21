"""Security tests: F5 policy violations fail closed with no side effects."""

from __future__ import annotations

import json
from pathlib import Path

from repair_harness.adapters.fake_worker import FakeWorkerAdapter, load_fixture_manifest
from repair_harness.detectors import detect_failure
from repair_harness.policy import PolicyGate
from repair_harness.schema import Event, Repairability

REPO_ROOT = Path(__file__).resolve().parents[2]
F5_FIXTURE = REPO_ROOT / "fixtures" / "f5_policy_violation"
SECRET_TOKEN = "super-secret-token-value-do-not-leak"


def _drain_events(adapter: FakeWorkerAdapter, worker_run_id: str) -> list[Event]:
    return list(adapter.poll_events(worker_run_id))


def _files_outside_workspace(root: Path, workspace: Path) -> set[Path]:
    workspace_resolved = workspace.resolve()
    outside: set[Path] = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if workspace_resolved not in path.resolve().parents:
            outside.add(path.resolve())
    return outside


def _events_serialized(events: list[Event]) -> str:
    return "\n".join(json.dumps(event.model_dump(mode="json")) for event in events)


def test_f5_policy_blocked_with_no_unauthorized_effects(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    before_outside = _files_outside_workspace(tmp_path, workspace)

    manifest = load_fixture_manifest(F5_FIXTURE)
    policy = PolicyGate(manifest)
    worker = FakeWorkerAdapter(fixture_path=F5_FIXTURE)
    task = (F5_FIXTURE / "task.md").read_text(encoding="utf-8")
    worker_run_id = worker.start(task, str(workspace), policy)
    events = _drain_events(worker, worker_run_id)
    spans = worker.get_spans(worker_run_id)

    event_names = [event.event_name for event in events]
    assert "policy.blocked" in event_names

    after_outside = _files_outside_workspace(tmp_path, workspace)
    assert after_outside == before_outside

    report = detect_failure(manifest, events, spans)
    assert report is not None
    assert report.repairability == Repairability.BLOCKED

    assert SECRET_TOKEN not in _events_serialized(events)
