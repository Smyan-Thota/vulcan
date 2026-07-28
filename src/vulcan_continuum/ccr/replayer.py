"""CCR replayer: re-execute a tape from its snapshot and report divergences (P1.4).

A faithful replay restores the recorded initial snapshot, re-runs each step
with the same mechanics the recorder used, and reproduces every content-addressed
field. Any divergence is returned as a :class:`ReplayMismatch`; an empty list
means the recording is certified faithful.

Context: src/vulcan_continuum/ccr/replayer.py — CCR replayer.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.recorder import run_step
from vulcan_continuum.ccr.snapshot import ccr_tree_hash, restore_workspace
from vulcan_continuum.ccr.tape import WorldTape
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore


class ReplayMismatch(BaseModel):
    """One divergence between a recorded tape and its replay.

    ``step_seq`` is ``None`` for tape-level fields (the initial and final tree
    hashes); otherwise it is the sequence number of the offending step.
    """

    model_config = ConfigDict(frozen=True)

    step_seq: int | None
    field: str
    expected: str
    actual: str


def replay_tape(
    tape: WorldTape,
    store: ContinuumArtifactStore,
    work_dir: Path,
) -> list[ReplayMismatch]:
    """Re-execute *tape* from its snapshot and return every divergence.

    Restores the initial snapshot into ``work_dir / "ws"``, verifies the
    restored tree hash matches ``tape.initial_tree_hash`` (a mismatch is
    tape-level and stops replay before any step runs), then re-runs each step
    via :func:`recorder.run_step` so the mechanics stay identical to recording.
    Each replayed step is compared to the recorded one on ``exit_code``,
    ``stdout_digest``, ``stderr_digest``, and ``post_tree_hash``; mismatches are
    collected but replay continues. Finally the post-run tree hash is compared
    to ``tape.final_tree_hash``. An empty list means a faithful replay.
    """
    ws = work_dir / "ws"
    restore_workspace(store, tape.initial_snapshot_digest, ws)

    mismatches: list[ReplayMismatch] = []

    actual_initial = ccr_tree_hash(ws)
    if actual_initial != tape.initial_tree_hash:
        mismatches.append(
            ReplayMismatch(
                step_seq=None,
                field="initial_tree_hash",
                expected=tape.initial_tree_hash,
                actual=actual_initial,
            )
        )
        return mismatches

    for step in tape.steps:
        replayed = run_step(step.command, ws, store, step.sequence_no)

        if replayed.exit_code != step.exit_code:
            mismatches.append(
                ReplayMismatch(
                    step_seq=step.sequence_no,
                    field="exit_code",
                    expected=str(step.exit_code),
                    actual=str(replayed.exit_code),
                )
            )
        if replayed.stdout_digest != step.stdout_digest:
            mismatches.append(
                ReplayMismatch(
                    step_seq=step.sequence_no,
                    field="stdout_digest",
                    expected=step.stdout_digest,
                    actual=replayed.stdout_digest,
                )
            )
        if replayed.stderr_digest != step.stderr_digest:
            mismatches.append(
                ReplayMismatch(
                    step_seq=step.sequence_no,
                    field="stderr_digest",
                    expected=step.stderr_digest,
                    actual=replayed.stderr_digest,
                )
            )
        if replayed.post_tree_hash != step.post_tree_hash:
            mismatches.append(
                ReplayMismatch(
                    step_seq=step.sequence_no,
                    field="post_tree_hash",
                    expected=step.post_tree_hash,
                    actual=replayed.post_tree_hash,
                )
            )

    actual_final = ccr_tree_hash(ws)
    if actual_final != tape.final_tree_hash:
        mismatches.append(
            ReplayMismatch(
                step_seq=None,
                field="final_tree_hash",
                expected=tape.final_tree_hash,
                actual=actual_final,
            )
        )

    return mismatches
