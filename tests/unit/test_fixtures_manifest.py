"""Unit tests for checked-in fixture manifests and repo tree hashes."""

from __future__ import annotations

from pathlib import Path

import pytest

from repair_harness.adapters.fake_worker import compute_tree_hash, load_fixture_manifest

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_ROOT = REPO_ROOT / "fixtures"

FIXTURE_DIRS = [
    "f1_tool_contract",
    "f2_state_drift",
    "f3_test_failure",
    "f4_no_progress",
    "f5_policy_violation",
]

REQUIRED_FILES = (
    "task.md",
    "tools.json",
    "inject_failure.py",
    "oracle.py",
    "manifest.json",
)


@pytest.mark.parametrize("fixture_name", FIXTURE_DIRS)
def test_fixture_manifest(fixture_name: str) -> None:
    fixture_path = FIXTURES_ROOT / fixture_name

    for name in REQUIRED_FILES:
        assert (fixture_path / name).is_file(), f"missing {name}"

    repo = fixture_path / "repo"
    assert repo.is_dir(), "missing repo/"

    manifest = load_fixture_manifest(fixture_path)
    assert manifest.fixture_id == f"{fixture_name}_v1"
    assert compute_tree_hash(repo) == manifest.initial_tree_hash
