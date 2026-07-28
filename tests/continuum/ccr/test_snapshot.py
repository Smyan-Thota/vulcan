"""Tests for the deterministic workspace snapshot module (P1.2)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from vulcan_continuum.ccr import CcrError
from vulcan_continuum.ccr.snapshot import (
    ccr_tree_hash,
    clean_workspace,
    restore_workspace,
    snapshot_workspace,
)
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore

_REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_REPO = _REPO_ROOT / "fixtures" / "f3_test_failure" / "repo"


def _make_store(tmp_path: Path, name: str) -> ContinuumArtifactStore:
    return ContinuumArtifactStore(tmp_path / name)


def test_snapshot_is_byte_reproducible_across_stores(tmp_path: Path) -> None:
    store_a = _make_store(tmp_path, "store_a")
    store_b = _make_store(tmp_path, "store_b")

    ref_a = snapshot_workspace(FIXTURE_REPO, store_a)
    ref_b = snapshot_workspace(FIXTURE_REPO, store_b)

    assert ref_a.digest == ref_b.digest
    assert ref_a.media_type == "application/x-tar"
    assert ref_a.path == "workspace/initial.tar"


def test_snapshot_ignores_pycache_and_pyc(tmp_path: Path) -> None:
    store_clean = _make_store(tmp_path, "store_clean")
    ref_clean = snapshot_workspace(FIXTURE_REPO, store_clean)

    dirty = tmp_path / "dirty_repo"
    shutil.copytree(FIXTURE_REPO, dirty)
    (dirty / "__pycache__").mkdir()
    (dirty / "__pycache__" / "junk.pyc").write_bytes(b"\x00" * 16)
    (dirty / "src" / "__pycache__").mkdir()
    (dirty / "src" / "__pycache__" / "more.pyc").write_bytes(b"\x00" * 16)
    (dirty / ".pytest_cache").mkdir()
    (dirty / "stray.pyc").write_bytes(b"\x00" * 16)

    store_dirty = _make_store(tmp_path, "store_dirty")
    ref_dirty = snapshot_workspace(dirty, store_dirty)

    assert ref_dirty.digest == ref_clean.digest
    # cleaning must have actually removed the caches from the dirty copy
    assert not (dirty / "__pycache__").exists()
    assert not (dirty / "src" / "__pycache__").exists()
    assert not (dirty / ".pytest_cache").exists()
    assert not (dirty / "stray.pyc").exists()


def test_restore_roundtrip_matches_tree_hash(tmp_path: Path) -> None:
    store = _make_store(tmp_path, "store")
    ref = snapshot_workspace(FIXTURE_REPO, store)

    dest = tmp_path / "restored"
    restore_workspace(store, ref.digest, dest)

    assert dest.is_dir()
    assert ccr_tree_hash(dest) == ccr_tree_hash(FIXTURE_REPO)


def test_restore_into_absent_destination_creates_it(tmp_path: Path) -> None:
    store = _make_store(tmp_path, "store")
    ref = snapshot_workspace(FIXTURE_REPO, store)

    dest = tmp_path / "freshly_created" / "nested"
    restore_workspace(store, ref.digest, dest)
    assert ccr_tree_hash(dest) == ccr_tree_hash(FIXTURE_REPO)


def test_restore_rejects_nonempty_destination(tmp_path: Path) -> None:
    store = _make_store(tmp_path, "store")
    ref = snapshot_workspace(FIXTURE_REPO, store)

    dest = tmp_path / "occupied"
    dest.mkdir()
    (dest / "blocker.txt").write_text("nope")

    with pytest.raises(CcrError):
        restore_workspace(store, ref.digest, dest)


def test_snapshot_rejects_symlink(tmp_path: Path) -> None:
    repo = tmp_path / "repo_with_link"
    shutil.copytree(FIXTURE_REPO, repo)
    (repo / "src" / "link_to_counter").symlink_to("counter.py")

    store = _make_store(tmp_path, "store")
    with pytest.raises(CcrError):
        snapshot_workspace(repo, store)


def test_clean_workspace_removes_caches(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    shutil.copytree(FIXTURE_REPO, root)
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "x.pyc").write_bytes(b"\x00")
    (root / "src" / "__pycache__").mkdir()
    (root / "src" / "__pycache__" / "y.pyc").write_bytes(b"\x00")
    (root / ".pytest_cache").mkdir()
    (root / "z.pyc").write_bytes(b"\x00")

    clean_workspace(root)

    assert not (root / "__pycache__").exists()
    assert not (root / "src" / "__pycache__").exists()
    assert not (root / ".pytest_cache").exists()
    assert not (root / "z.pyc").exists()
    # regular source files untouched
    assert (root / "src" / "counter.py").exists()


def test_ccr_tree_hash_is_stable_and_cache_safe(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    shutil.copytree(FIXTURE_REPO, a)
    shutil.copytree(FIXTURE_REPO, b)
    (b / "__pycache__").mkdir()
    (b / "__pycache__" / "junk.pyc").write_bytes(b"\x00" * 8)

    assert ccr_tree_hash(a) == ccr_tree_hash(b)
    # and matches a direct hash of the clean fixture
    assert ccr_tree_hash(a) == ccr_tree_hash(FIXTURE_REPO)
