"""Episode artifact persistence integration tests."""

from __future__ import annotations

import json

import pytest

from repair_harness.episode_store import EpisodeStore
from repair_harness.runner import run_demo, run_episode
from repair_harness.schema import SCHEMA_VERSION, EpisodeRecord


class TestEpisodeArtifacts:
    def test_run_produces_jsonl(self, artifacts_dir) -> None:
        result = run_episode("f1_tool_contract", artifacts_dir)
        store = EpisodeStore(artifacts_dir)
        records = store.read_run(result.run_id)
        assert len(records) >= 1
        assert records[-1].episode_id == result.episode_id

    def test_episode_snapshot_json(self, artifacts_dir) -> None:
        result = run_episode("f2_state_drift", artifacts_dir)
        snapshot = artifacts_dir / "episodes" / result.episode_id / "episode.json"
        assert snapshot.is_file()
        payload = json.loads(snapshot.read_text(encoding="utf-8"))
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["fixture_id"] == "f2_state_drift_v1"

    def test_episode_validates_round_trip(self, artifacts_dir) -> None:
        result = run_episode("f3_test_failure", artifacts_dir)
        raw = result.record.model_dump_json()
        round_tripped = EpisodeRecord.model_validate_json(raw)
        assert round_tripped.episode_id == result.episode_id

    def test_demo_produces_five_episodes(self, artifacts_dir) -> None:
        results = run_demo(artifacts_dir)
        assert len(results) == 5
        fixture_ids = {r.fixture_id for r in results}
        assert "f1_tool_contract_v1" in fixture_ids
        assert "f5_policy_violation_v1" in fixture_ids

    def test_artifacts_content_addressed(self, artifacts_dir) -> None:
        result = run_episode("f4_no_progress", artifacts_dir)
        assert result.record.artifacts
        objects_dir = artifacts_dir / "objects"
        assert objects_dir.is_dir()
        for ref in result.record.artifacts:
            blob = objects_dir / ref.digest[:2] / ref.digest[2:]
            assert blob.is_file(), f"missing blob for {ref.path}"

    def test_idempotent_rerun_appends(self, artifacts_dir) -> None:
        first = run_episode("f1_tool_contract", artifacts_dir)
        second = run_episode("f1_tool_contract", artifacts_dir)
        store = EpisodeStore(artifacts_dir)
        assert store.count(first.run_id) >= 1
        assert second.episode_id != first.episode_id
