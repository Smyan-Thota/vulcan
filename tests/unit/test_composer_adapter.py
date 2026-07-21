"""Unit tests for Composer worker adapter."""

from __future__ import annotations

from pathlib import Path

import pytest

from repair_harness.adapters.composer import (
    ComposerAvailability,
    ComposerWorkerAdapter,
)
from repair_harness.policy import PolicyGate
from repair_harness.schema import FailureClass

from helpers_repair import make_manifest

RECORDED_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "recorded"


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "workspace"
    ws.mkdir()
    return ws


def test_composer_start_poll_inspect_lifecycle(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="success")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("fix counter", str(workspace), policy)
    events = list(adapter.poll_events(worker_run_id))
    artifacts = adapter.inspect_artifacts(worker_run_id)

    assert worker_run_id.startswith("worker_")
    assert len(events) >= 2
    assert artifacts.artifacts


def test_unavailable_provider_blocked_cleanly(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="unavailable")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("task", str(workspace), policy)
    events = list(adapter.poll_events(worker_run_id))
    run = adapter._runs[worker_run_id]

    assert run.availability == ComposerAvailability.BLOCKED_UNAVAILABLE
    assert run.error is not None
    assert any(event.event_name == "policy.blocked" for event in events)


def test_replay_authority_harness_events_not_provider_traces(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="success")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("task", str(workspace), policy)
    authority = adapter.replay_authority(worker_run_id)

    assert authority["authority"] == "harness_event_log"
    assert authority["harness_event_count"] > 0
    assert authority["provider_trace_used_for_replay"] is False
    assert "provider_events" in str(adapter._runs[worker_run_id].provider_trace)


def test_cancel_emits_blocked_event(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="success")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("task", str(workspace), policy)
    adapter.cancel(worker_run_id, "budget exhausted")
    events = list(adapter.poll_events(worker_run_id))

    run = adapter._runs[worker_run_id]
    assert run.availability == ComposerAvailability.BLOCKED_CANCELLED
    assert any(
        event.event_name == "policy.blocked"
        and event.attributes.get("blocked_reason") == "adapter.worker.cancelled"
        for event in events
    )


def test_timeout_blocked_cleanly(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="timeout")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("task", str(workspace), policy)
    run = adapter._runs[worker_run_id]

    assert run.availability == ComposerAvailability.BLOCKED_TIMEOUT
    assert "timeout" in (run.error or "").lower()


def test_live_blocked_without_cursor_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT)
    assert adapter.live_credentials_present is False
    assert adapter.availability == ComposerAvailability.BLOCKED_NO_CREDENTIALS
