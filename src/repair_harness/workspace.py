"""Disposable isolated workspaces with canonical tree hashing."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from repair_harness.artifacts import sha256_digest
from repair_harness.schema import Sha256Digest


class WorkspaceSecurityError(Exception):
    """Raised when a path or symlink violates workspace policy."""


class WorkspaceMutationError(Exception):
    """Raised when an immutable baseline workspace was mutated."""


def canonicalize_path(workspace_root: Path, relative_path: str) -> Path:
    """Resolve *relative_path* inside *workspace_root*; reject escapes."""
    root = workspace_root.resolve()
    if not relative_path or relative_path.strip() == "":
        msg = "empty path"
        raise WorkspaceSecurityError(msg)

    candidate = Path(relative_path)
    if candidate.is_absolute():
        msg = f"absolute path not allowed: {relative_path!r}"
        raise WorkspaceSecurityError(msg)

    parts: list[str] = []
    for part in candidate.parts:
        if part in ("", "."):
            continue
        if part == "..":
            msg = f"path traversal not allowed: {relative_path!r}"
            raise WorkspaceSecurityError(msg)
        parts.append(part)

    resolved = (root / Path(*parts)).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        msg = f"path escapes workspace: {relative_path!r}"
        raise WorkspaceSecurityError(msg) from exc
    return resolved


def _is_safe_symlink(link_path: Path, workspace_root: Path) -> bool:
    root = workspace_root.resolve()
    if not link_path.is_symlink():
        return True
    target_raw = os.readlink(link_path)
    if os.path.isabs(target_raw):
        resolved = Path(target_raw).resolve()
    else:
        target = os.path.normpath(os.path.join(str(link_path.parent), target_raw))
        resolved = (link_path.parent / target).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        msg = f"unsafe symlink target: {link_path} -> {target_raw}"
        raise WorkspaceSecurityError(msg) from exc
    return True


def compute_tree_hash(workspace_root: Path) -> Sha256Digest:
    """SHA-256 over canonical sorted file listing and per-file digests."""
    root = workspace_root.resolve()
    if not root.is_dir():
        msg = f"workspace root is not a directory: {root}"
        raise ValueError(msg)

    entries: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        current = Path(dirpath)
        for name in sorted(filenames):
            file_path = current / name
            if file_path.is_symlink():
                _is_safe_symlink(file_path, root)
                rel = file_path.relative_to(root).as_posix()
                link_target = os.readlink(file_path)
                entries.append(f"{rel}\tsymlink\t{link_target}\n")
                continue
            rel = file_path.relative_to(root).as_posix()
            digest = sha256_digest(file_path.read_bytes())
            entries.append(f"{rel}\tfile\t{digest}\n")

    canonical = "".join(sorted(entries))
    return sha256_digest(canonical.encode("utf-8"))


def _copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(
        source,
        destination,
        symlinks=True,
        ignore_dangling_symlinks=False,
    )


@dataclass
class WorkspaceSnapshot:
    """A point-in-time workspace tree; baselines are frozen after creation."""

    root: Path
    tree_hash: Sha256Digest
    _frozen: bool = field(default=False, repr=False)

    def freeze(self) -> WorkspaceSnapshot:
        self._frozen = True
        return self

    def assert_unchanged(self) -> None:
        current = compute_tree_hash(self.root)
        if current != self.tree_hash:
            msg = (
                f"baseline workspace mutated: expected {self.tree_hash}, got {current}"
            )
            raise WorkspaceMutationError(msg)

    def read_file_text(self, relative_path: str) -> str:
        path = canonicalize_path(self.root, relative_path)
        return path.read_text(encoding="utf-8")

    def write_file_text(self, relative_path: str, content: str) -> None:
        if self._frozen:
            msg = "cannot write to frozen baseline workspace"
            raise WorkspaceMutationError(msg)
        path = canonicalize_path(self.root, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def file_digest(self, relative_path: str) -> Sha256Digest:
        path = canonicalize_path(self.root, relative_path)
        return sha256_digest(path.read_bytes())

    def refresh_hash(self) -> Sha256Digest:
        self.tree_hash = compute_tree_hash(self.root)
        return self.tree_hash

    def clone(self) -> WorkspaceSnapshot:
        """Create a mutable copy of this workspace in a new temp directory."""
        dest = Path(tempfile.mkdtemp(prefix="repair_ws_"))
        _copy_tree(self.root, dest)
        return WorkspaceSnapshot(root=dest, tree_hash=compute_tree_hash(dest))


class WorkspaceFactory:
    """Manages baseline and repair-isolated workspace snapshots."""

    def __init__(self, repo_source: Path) -> None:
        source = repo_source.resolve()
        if not source.is_dir():
            msg = f"repo source is not a directory: {source}"
            raise ValueError(msg)
        dest = Path(tempfile.mkdtemp(prefix="baseline_ws_"))
        _copy_tree(source, dest)
        tree_hash = compute_tree_hash(dest)
        self.baseline = WorkspaceSnapshot(root=dest, tree_hash=tree_hash).freeze()

    @classmethod
    def from_fixture(cls, fixture_root: Path) -> WorkspaceFactory:
        repo = fixture_root / "repo"
        if not repo.is_dir():
            msg = f"fixture repo missing: {repo}"
            raise FileNotFoundError(msg)
        return cls(repo)

    def create_repair_workspace(self) -> WorkspaceSnapshot:
        """Return a fresh mutable workspace cloned from the frozen baseline."""
        self.baseline.assert_unchanged()
        return self.baseline.clone()

    def cleanup(self) -> None:
        for path in (self.baseline.root,):
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
