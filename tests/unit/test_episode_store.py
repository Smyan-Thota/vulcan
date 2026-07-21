"""Unit tests for JSONL episode storage."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from repair_harness.episode_store import EpisodeStore
from repair_harness.schema import (
    EpisodeMode,
    EpisodeRecord,
    WorkerInfo,
    WorkspaceInfo,
    new_episode_id,
    new_run_id,
    new_worker_id,
)

_TS = datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)
_TREE = "a" * 64
_POLICY = "b" * 64


def _episode(run_id: str, episode_id: str, attempt: int = 0) -> EpisodeRecord:
    return EpisodeRecord(
        run_id=run_id,
        episode_id=episode_id,
        fixture_id="f3_test_failure_v1",
        attempt=attempt,
        mode=EpisodeMode.BASELINE,
        worker=WorkerInfo(adapter="fake", worker_id=new_worker_id(), version="0.1.0"),
        workspace=WorkspaceInfo(base_commit="abc", tree_hash=_TREE, policy_hash=_POLICY),
        created_at=_TS,
    )


class TestEpisodeStore:
    def test_append_and_read_run(self, tmp_path) -> None:
        store = EpisodeStore(tmp_path)
        run_id = new_run_id()
        ep1 = _episode(run_id, new_episode_id(), attempt=0)
        ep2 = _episode(run_id, new_episode_id(), attempt=1)

        store.append(ep1)
        store.append(ep2)

        records = store.read_run(run_id)
        assert len(records) == 2
        assert records[0].episode_id == ep1.episode_id
        assert records[1].attempt == 1
        assert store.count(run_id) == 2

    def test_find_by_episode_id(self, tmp_path) -> None:
        store = EpisodeStore(tmp_path)
        run_id = new_run_id()
        episode_id = new_episode_id()
        store.append(_episode(run_id, episode_id))

        found = store.find_by_episode_id(episode_id)
        assert found is not None
        assert found.run_id == run_id

    def test_read_missing_run_returns_empty(self, tmp_path) -> None:
        store = EpisodeStore(tmp_path)
        assert store.read_run(new_run_id()) == []

    def test_rejects_corrupt_jsonl(self, tmp_path) -> None:
        store = EpisodeStore(tmp_path)
        run_id = new_run_id()
        store.append(_episode(run_id, new_episode_id()))
        path = store._episode_path(run_id)
        with path.open("a", encoding="utf-8") as handle:
            handle.write("{not valid json}\n")

        with pytest.raises(ValueError, match="invalid episode record"):
            store.read_run(run_id)
