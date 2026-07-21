"""Unit tests for Grok supervisor adapter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from repair_harness.episode_store import EpisodeStore
from repair_harness.schema import new_episode_id, new_span_id
from repair_harness.supervisor.base import ControlPlaneOperation, CONTROL_PLANE_SCHEMAS
from repair_harness.supervisor.deterministic import DeterministicSupervisor
from repair_harness.supervisor.gates import SupervisorGate, SupervisorGateError
from repair_harness.supervisor.grok import GrokSupervisor

from conftest import make_sample_episode

RECORDED_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "recorded"


@pytest.fixture
def artifacts_dir(tmp_path: Path) -> Path:
    root = tmp_path / "artifacts"
    root.mkdir()
    return root


@pytest.fixture
def persisted_episode(artifacts_dir: Path):
    episode = make_sample_episode(fixture_id="f3_test_failure_v1")
    EpisodeStore(artifacts_dir).append(episode)
    return episode


def test_control_plane_schemas_reject_unknown_keys() -> None:
    gate = SupervisorGate()
    with pytest.raises(SupervisorGateError, match="invalid control-plane payload"):
        gate.validate_request(
            ControlPlaneOperation.APPLY_REPAIR,
            {"repair_id": "rep_" + "a" * 32, "shell": "rm -rf /"},
        )


def test_all_control_plane_operations_have_schemas() -> None:
    for operation in ControlPlaneOperation:
        assert operation.value in CONTROL_PLANE_SCHEMAS


def test_apply_repair_schema_accepts_repair_id_only() -> None:
    gate = SupervisorGate()
    repair_id = "rep_" + "b" * 32
    gate.validate_apply_repair_payload({"repair_id": repair_id})


def test_deterministic_supervisor_inspect_trace(artifacts_dir: Path, persisted_episode) -> None:
    supervisor = DeterministicSupervisor(artifacts_dir)
    result = supervisor.inspect_trace(persisted_episode.episode_id)
    assert result["episode_id"] == persisted_episode.episode_id
    assert len(result["spans"]) == len(persisted_episode.spans)


def test_deterministic_fallback_without_credentials(
    artifacts_dir: Path,
    persisted_episode,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    supervisor = GrokSupervisor(artifacts_dir, recorded_root=RECORDED_ROOT)
    assert supervisor.live_credentials_present is False
    response = supervisor.call(
        ControlPlaneOperation.RENDER_REPORT,
        {"episode_id": persisted_episode.episode_id},
    )
    assert response.ok is True
    assert response.source in {"deterministic", "recorded"}
    assert response.availability.value == "blocked_no_credentials"


def test_grok_redacts_secrets_in_request_log(
    artifacts_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    supervisor = GrokSupervisor(artifacts_dir, recorded_root=RECORDED_ROOT)
    supervisor._log_request(
        ControlPlaneOperation.GET_ARTIFACT,
        {"digest": "a" * 64, "token": "Bearer sk-live-secret"},
    )
    logged = json.dumps(supervisor.request_log)
    assert "sk-live-secret" not in logged
    assert "[REDACTED]" in logged


def test_classify_failure_requires_valid_evidence_ids(
    artifacts_dir: Path,
    persisted_episode,
) -> None:
    supervisor = DeterministicSupervisor(artifacts_dir)
    digest = "c" * 64
    report = supervisor.classify_failure(persisted_episode.episode_id, digest)
    assert report is not None
    assert report.evidence_span_ids


def test_apply_repair_rejects_shell_text() -> None:
    gate = SupervisorGate()
    with pytest.raises(SupervisorGateError, match="Additional properties|repair_id only"):
        gate.validate_apply_repair_payload(
            {
                "repair_id": "rep_" + "d" * 32,
                "command": "python exploit.py",
            }
        )


def test_recorded_classify_failure_contract(
    artifacts_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    recorded = json.loads((RECORDED_ROOT / "grok_classify_failure.json").read_text(encoding="utf-8"))
    span_ids = recorded["result"]["failure_report"]["evidence_span_ids"]
    episode = make_sample_episode(episode_id=new_episode_id(), fixture_id="f3_test_failure_v1")
    data = episode.model_dump()
    data["spans"] = [
        {**episode.spans[0].model_dump(), "span_id": span_ids[0]},
        {**episode.spans[1].model_dump(), "span_id": span_ids[0]},
        {**episode.spans[2].model_dump(), "span_id": span_ids[1]},
    ]
    data["events"] = [
        {**event.model_dump(), "span_id": span_ids[0]} for event in episode.events
    ]
    episode = type(episode).model_validate(data)
    EpisodeStore(artifacts_dir).append(episode)

    request = dict(recorded["request"])
    request["episode_id"] = episode.episode_id

    supervisor = GrokSupervisor(artifacts_dir, recorded_root=RECORDED_ROOT)
    response = supervisor.call(ControlPlaneOperation.CLASSIFY_FAILURE, request)
    assert response.ok is True
    assert response.source == "recorded"
    assert response.result["failure_report"]["failure_class"] == "F3"
