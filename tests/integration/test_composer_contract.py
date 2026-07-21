"""Integration tests for mocked Composer adapter contract."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from repair_harness.adapters.composer import ComposerAvailability, ComposerWorkerAdapter
from repair_harness.policy import PolicyGate
from repair_harness.schema import FailureClass

from helpers_repair import make_manifest

RECORDED_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "recorded"


def test_mocked_composer_start_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="success")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("repair counter", str(workspace), policy)
    events = list(adapter.poll_events(worker_run_id))

    assert worker_run_id.startswith("worker_")
    assert events
    assert adapter.replay_authority(worker_run_id)["provider_trace_used_for_replay"] is False


def test_composer_unavailable_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="unavailable")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("task", str(workspace), policy)
    run = adapter._runs[worker_run_id]

    assert run.availability == ComposerAvailability.BLOCKED_UNAVAILABLE
    assert run.error


def test_composer_timeout_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="timeout")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("task", str(workspace), policy)
    run = adapter._runs[worker_run_id]

    assert run.availability == ComposerAvailability.BLOCKED_TIMEOUT


def test_composer_cancel_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT, scenario="success")
    policy = PolicyGate(make_manifest(FailureClass.F3))

    worker_run_id = adapter.start("task", str(workspace), policy)
    adapter.cancel(worker_run_id, "user cancelled")
    events = list(adapter.poll_events(worker_run_id))

    assert any(event.event_name == "policy.blocked" for event in events)


def test_live_composer_blocked_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    adapter = ComposerWorkerAdapter(recorded_root=RECORDED_ROOT)
    assert adapter.live_credentials_present is False
    assert adapter.availability == ComposerAvailability.BLOCKED_NO_CREDENTIALS
    assert os.environ.get("CURSOR_API_KEY") is None
