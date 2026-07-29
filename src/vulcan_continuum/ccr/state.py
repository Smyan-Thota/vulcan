"""CCR state reconstruction: prefix replay and workspace diffs (P7.2).

The engine and the revert proposer need the workspace *state* at any point of
a recorded run, not just a verify verdict. ``replay_prefix`` rebuilds the
workspace as it was immediately before a chosen step — restore the initial
snapshot, then re-execute the steps before it with the recorder's exact
mechanics, minus the digest comparison (this is state reconstruction, not
verification). ``diff_workspaces`` compares two trees file-by-file, and
``step_footprint`` composes the two to name exactly which files one step
touched: the blame footprint.

Context: src/vulcan_continuum/ccr/state.py — CCR state reconstruction.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.recorder import run_step
from vulcan_continuum.ccr.snapshot import clean_workspace, restore_workspace
from vulcan_continuum.ccr.tape import CcrError, WorldTape
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore


class FileDelta(BaseModel):
    """One file-level change from workspace A to workspace B.

    ``change`` is ``"added"`` when the file exists only in B, ``"removed"``
    when it exists only in A, and ``"modified"`` when it exists in both with
    different bytes.
    """

    model_config = ConfigDict(frozen=True)

    file_relpath: str
    change: Literal["added", "removed", "modified"]


def replay_prefix(
    tape: WorldTape,
    store: ContinuumArtifactStore,
    work_dir: Path,
    *,
    upto_step: int,
) -> Path:
    """Rebuild the workspace as it was immediately before step ``upto_step``.

    Restores the initial snapshot into ``work_dir / "ws"`` and re-executes the
    steps with ``sequence_no < upto_step`` via :func:`recorder.run_step`, so
    the mechanics (cwd, env, output capture) stay identical to recording and
    to :func:`replayer.replay_tape`. ``upto_step == 0`` yields the pristine
    snapshot; ``upto_step == len(tape.steps)`` is a full replay. Raises
    :class:`CcrError` if ``upto_step`` is outside ``0..len(tape.steps)``.
    Returns ``work_dir / "ws"``.
    """
    if not 0 <= upto_step <= len(tape.steps):
        msg = f"upto_step must be in 0..{len(tape.steps)}, got {upto_step}"
        raise CcrError(msg)

    ws = work_dir / "ws"
    restore_workspace(store, tape.initial_snapshot_digest, ws)

    for step in tape.steps[:upto_step]:
        run_step(step.command, ws, store, step.sequence_no)

    return ws


def _regular_file_bytes(root: Path) -> dict[str, bytes]:
    """Map POSIX relpath to file bytes for every regular file under *root*."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    }


def diff_workspaces(a: Path, b: Path) -> tuple[FileDelta, ...]:
    """Diff workspaces *a* and *b* file-by-file, sorted by ``file_relpath``.

    Both sides are cleaned with :func:`snapshot.clean_workspace` first — the
    only mutation applied to the inputs — so Python/pytest caches cannot
    masquerade as changes. Only regular files are compared, by bytes.
    """
    clean_workspace(a)
    clean_workspace(b)

    a_files = _regular_file_bytes(a)
    b_files = _regular_file_bytes(b)

    deltas: list[FileDelta] = []
    for relpath in sorted(set(a_files) | set(b_files)):
        if relpath not in a_files:
            deltas.append(FileDelta(file_relpath=relpath, change="added"))
        elif relpath not in b_files:
            deltas.append(FileDelta(file_relpath=relpath, change="removed"))
        elif a_files[relpath] != b_files[relpath]:
            deltas.append(FileDelta(file_relpath=relpath, change="modified"))
    return tuple(deltas)


def step_footprint(
    tape: WorldTape,
    store: ContinuumArtifactStore,
    work_dir: Path,
    *,
    step: int,
) -> tuple[FileDelta, ...]:
    """Exactly which files step ``step`` touched.

    Diffs the prefix replay immediately before the step against the one
    immediately after it, reconstructed in separate subdirs of *work_dir*.
    Raises :class:`CcrError` (via :func:`replay_prefix`) if ``step`` is not a
    valid step index.
    """
    before = replay_prefix(tape, store, work_dir / "before", upto_step=step)
    after = replay_prefix(tape, store, work_dir / "after", upto_step=step + 1)
    return diff_workspaces(before, after)
