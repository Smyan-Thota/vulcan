"""Deterministic workspace snapshots for Certified Causal Replay (P1.2).

A CCR snapshot is a byte-reproducible tar archive of a workspace tree plus a
cache-safe tree hash. Byte reproducibility is achieved by stripping volatile
filesystem metadata (mtime/uid/gid/uname/gname), refusing symlinks, and
removing Python/pytest caches before hashing or archiving.

Context: src/vulcan_continuum/ccr/snapshot.py — CCR deterministic snapshots.
"""

from __future__ import annotations

import io
import shutil
import tarfile
from pathlib import Path

from repair_harness.schema import ArtifactRef
from repair_harness.workspace import compute_tree_hash

from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore

_CACHE_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache"})
_SNAPSHOT_PATH = "workspace/initial.tar"
_SNAPSHOT_MEDIA_TYPE = "application/x-tar"


def clean_workspace(root: Path) -> None:
    """Remove ``__pycache__``/``.pytest_cache`` dirs and ``*.pyc`` files under *root*.

    Caches and compiled bytecode carry host-specific timestamps and paths that
    break byte-reproducible snapshots and tree hashes, so they are deleted
    in place before any hashing or archiving.
    """
    cache_dirs: list[Path] = []
    for path in root.rglob("*"):
        if path.is_dir() and path.name in _CACHE_DIR_NAMES:
            cache_dirs.append(path)
    for d in cache_dirs:
        if d.exists():
            shutil.rmtree(d)
    for path in root.rglob("*.pyc"):
        if path.is_file():
            path.unlink()


def ccr_tree_hash(root: Path) -> str:
    """Cache-safe canonical tree hash of *root*.

    Cleans caches first (so ``__pycache__``/``.pytest_cache`` cannot perturb the
    hash), then delegates to ``repair_harness.workspace.compute_tree_hash``.
    """
    clean_workspace(root)
    return compute_tree_hash(root)


def snapshot_workspace(root: Path, store: ContinuumArtifactStore) -> ArtifactRef:
    """Archive *root* into *store* as a byte-reproducible tar artifact.

    The archive is deterministic: caches are stripped, symlinks are rejected,
    entries are written in sorted POSIX-relative order, and every TarInfo has
    ``mtime=uid=gid=0`` with empty ``uname``/``gname``. File modes are preserved;
    directory modes are normalized to ``0o755``.
    """
    clean_workspace(root)

    entries = sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix())

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path in entries:
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                msg = f"symlinks are not permitted in a CCR snapshot: {rel}"
                raise CcrError(msg)

            tarinfo = tar.gettarinfo(path, arcname=rel)
            tarinfo.mtime = 0
            tarinfo.uid = 0
            tarinfo.gid = 0
            tarinfo.uname = ""
            tarinfo.gname = ""

            if path.is_dir():
                tarinfo.mode = 0o755
                tar.addfile(tarinfo)
            elif path.is_file():
                tarinfo.mode = path.stat().st_mode & 0o777
                with path.open("rb") as f:
                    tar.addfile(tarinfo, f)
            else:
                # Skip sockets, fifos, device files — fixtures contain none,
                # and including them would break reproducibility.
                continue

    return store.put_bytes(
        buf.getvalue(),
        path=_SNAPSHOT_PATH,
        media_type=_SNAPSHOT_MEDIA_TYPE,
        include_preview=False,
    )


def restore_workspace(
    store: ContinuumArtifactStore, digest: str, dest: Path
) -> None:
    """Extract a snapshot artifact into *dest*, which must be empty or absent.

    Uses the ``data`` extraction filter so restored entries never carry
    dangerous metadata or escape the destination.
    """
    if dest.exists():
        if dest.is_dir() and any(dest.iterdir()):
            msg = f"restore destination must be empty: {dest}"
            raise CcrError(msg)
        if not dest.is_dir():
            msg = f"restore destination must be a directory: {dest}"
            raise CcrError(msg)
    else:
        dest.mkdir(parents=True)

    data = store.get_bytes(digest)
    buf = io.BytesIO(data)
    with tarfile.open(fileobj=buf, mode="r", format=tarfile.USTAR_FORMAT) as tar:
        tar.extractall(dest, filter="data")
