"""Integration tests for mocked Grok supervisor contract."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from repair_harness.episode_store import EpisodeStore
from repair_harness.schema import FailureClass
from repair_harness.supervisor.base import ControlPlaneOperation, SupervisorAvailability
from repair_harness.supervisor.grok import GrokSupervisor

from conftest import make_sample_episode

RECORDED_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "recorded"


def test_mocked_grok_classify_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    episode = make_sample_episode(fixture_id="f3_test_failure_v1")
    EpisodeStore(artifacts).append(episode)

    supervisor = GrokSupervisor(artifacts, recorded_root=RECORDED_ROOT)
    span_ids = [episode.spans[0].span_id, episode.spans[-1].span_id]
    response = supervisor.call(
        ControlPlaneOperation.CLASSIFY_FAILURE,
        {"episode_id": episode.episode_id, "evidence_span_ids": span_ids},
    )
    assert response.ok in {True, False}
    assert response.source in {"deterministic", "recorded"}


def test_mocked_grok_apply_repair_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    episode = make_sample_episode(fixture_id="f3_test_failure_v1")
    EpisodeStore(artifacts).append(episode)

    supervisor = GrokSupervisor(artifacts, recorded_root=RECORDED_ROOT)
    repair_id = episode.repair_plans[0].repair_id
    response = supervisor.call(
        ControlPlaneOperation.APPLY_REPAIR,
        {"repair_id": repair_id},
    )
    assert response.ok is True
    assert response.result["repair_id"] == repair_id


def test_live_grok_blocked_without_credentials(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    supervisor = GrokSupervisor(tmp_path / "artifacts", recorded_root=RECORDED_ROOT)
    assert supervisor.live_credentials_present is False
    assert supervisor.availability == SupervisorAvailability.BLOCKED_NO_CREDENTIALS


def test_grok_replay_semantic_uses_recorded_fixture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    episode = make_sample_episode(fixture_id="f3_test_failure_v1")
    EpisodeStore(artifacts).append(episode)

    supervisor = GrokSupervisor(artifacts, recorded_root=RECORDED_ROOT)
    response = supervisor.call(
        ControlPlaneOperation.REPLAY,
        {"episode_id": episode.episode_id, "mode": "semantic"},
    )
    assert response.ok is True
    assert response.result["availability"] == "available"
    assert response.result["fidelity"] == "same_contract"
