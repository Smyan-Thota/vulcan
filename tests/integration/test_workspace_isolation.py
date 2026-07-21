"""Integration tests for workspace isolation and baseline immutability."""

from __future__ import annotations

import pytest

from repair_harness.schema import FailureClass
from repair_harness.workspace import (
    WorkspaceFactory,
    WorkspaceMutationError,
    WorkspaceSecurityError,
    canonicalize_path,
    compute_tree_hash,
)

from helpers_repair import write_minimal_repo


def test_baseline_unchanged_after_repair_workspace_clone(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F3)
    factory = WorkspaceFactory(repo)
    baseline_hash = factory.baseline.tree_hash

    repair_ws = factory.create_repair_workspace()
    repair_ws.write_file_text("src/count.py", "def count(n): return n\n")
    repair_ws.refresh_hash()

    factory.baseline.assert_unchanged()
    assert factory.baseline.tree_hash == baseline_hash
    assert repair_ws.tree_hash != baseline_hash


def test_tree_hash_stable_for_same_content(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F1)
    h1 = compute_tree_hash(repo)
    h2 = compute_tree_hash(repo)
    assert h1 == h2


def test_frozen_baseline_rejects_writes(tmp_path) -> None:
    repo = tmp_path / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F1)
    factory = WorkspaceFactory(repo)

    with pytest.raises(WorkspaceMutationError, match="frozen"):
        factory.baseline.write_file_text("tools.json", "{}")


def test_canonicalize_rejects_traversal(tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "safe.txt").write_text("ok", encoding="utf-8")

    with pytest.raises(WorkspaceSecurityError, match="traversal"):
        canonicalize_path(repo, "../outside")

    with pytest.raises(WorkspaceSecurityError, match="absolute"):
        canonicalize_path(repo, "/etc/passwd")


def test_unsafe_symlink_rejected(tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    (repo / "escape").symlink_to(outside)

    with pytest.raises(WorkspaceSecurityError, match="unsafe symlink"):
        compute_tree_hash(repo)


def test_from_fixture_layout(tmp_path) -> None:
    fixture = tmp_path / "f3"
    repo = fixture / "repo"
    write_minimal_repo(repo, failure_class=FailureClass.F3)
    factory = WorkspaceFactory.from_fixture(fixture)
    assert factory.baseline.tree_hash == compute_tree_hash(repo)
