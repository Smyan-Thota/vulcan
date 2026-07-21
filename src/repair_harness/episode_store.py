"""Append-only JSONL episode storage."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from pydantic import ValidationError

from repair_harness.schema import EpisodeRecord


class EpisodeStore:
    """Persist episode records as append-only JSONL under ``<root>/episodes/``."""

    def __init__(self, artifacts_root: Path | str) -> None:
        self.root = Path(artifacts_root)
        self.episodes_dir = self.root / "episodes"
        self.episodes_dir.mkdir(parents=True, exist_ok=True)

    def _episode_path(self, run_id: str) -> Path:
        return self.episodes_dir / f"{run_id}.jsonl"

    def append(self, record: EpisodeRecord) -> Path:
        path = self._episode_path(record.run_id)
        line = record.model_dump_json()
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.write("\n")
        return path

    def read_run(self, run_id: str) -> list[EpisodeRecord]:
        path = self._episode_path(run_id)
        if not path.exists():
            return []
        records: list[EpisodeRecord] = []
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                records.append(EpisodeRecord.model_validate_json(line))
            except ValidationError as exc:
                msg = f"invalid episode record at {path}:{line_number}"
                raise ValueError(msg) from exc
        return records

    def iter_run(self, run_id: str) -> Iterator[EpisodeRecord]:
        for record in self.read_run(run_id):
            yield record

    def find_by_episode_id(self, episode_id: str) -> EpisodeRecord | None:
        for path in sorted(self.episodes_dir.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                payload = json.loads(line)
                if payload.get("episode_id") == episode_id:
                    return EpisodeRecord.model_validate(payload)
        return None

    def count(self, run_id: str) -> int:
        return len(self.read_run(run_id))
