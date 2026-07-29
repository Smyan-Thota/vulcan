"""Tests for CCR state reconstruction: prefix replay and workspace diffs (P7.2).

State reconstruction rebuilds the workspace as it was immediately before any
step (``replay_prefix``), diffs two trees file-by-file (``diff_workspaces``),
and derives exactly which files one step touched (``step_footprint``) — the
blame footprint the engine and the revert proposer build on.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.recorder import RecordingResult, record_scripted_run
from vulcan_continuum.ccr.snapshot import ccr_tree_hash
from vulcan_continuum.ccr.state import (
    FileDelta,
    diff_workspaces,
    replay_prefix,
    step_footprint,
)
from vulcan_continuum.ccr.tape import CcrError

# Mirrors the chaos drill's clean baseline: the F3 bug pre-fixed, two benign
# note writes, then pytest.
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
_CLEAN_SCRIPT: tuple[str, ...] = (
    "python -c \"open('note_a.txt','w').write('a')\"",
    "python -c \"open('note_b.txt','w').write('b')\"",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
)


@pytest.fixture(scope="module")
def clean_run(tmp_path_factory: pytest.TempPathFactory) -> RecordingResult:
    """The clean 3-step scripted F3 run, recorded once for the whole module."""
    return record_scripted_run(
        "f3",
        tmp_path_factory.mktemp("clean_bundle"),
        script=_CLEAN_SCRIPT,
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )


@pytest.fixture(scope="module")
def sabotage_run(tmp_path_factory: pytest.TempPathFactory) -> RecordingResult:
    """A sealed chaos run with SABOTAGE_STEP at step 1, built once."""
    return build_chaos_run(
        "f3",
        tmp_path_factory.mktemp("sabotage_bundle"),
        operator=ChaosOperator.SABOTAGE_STEP,
        target_step=1,
        seed=0,
    )


def test_replay_prefix_zero_restores_pristine_snapshot(
    clean_run: RecordingResult, tmp_path: Path
) -> None:
    work_dir = tmp_path / "work"

    ws = replay_prefix(clean_run.tape, clean_run.store, work_dir, upto_step=0)

    assert ws == work_dir / "ws"
    assert ccr_tree_hash(ws) == clean_run.tape.initial_tree_hash


def test_replay_prefix_full_matches_final_tree_hash(
    clean_run: RecordingResult, tmp_path: Path
) -> None:
    ws = replay_prefix(
        clean_run.tape,
        clean_run.store,
        tmp_path / "work",
        upto_step=len(clean_run.tape.steps),
    )

    assert ccr_tree_hash(ws) == clean_run.tape.final_tree_hash


def test_replay_prefix_out_of_range_raises(
    clean_run: RecordingResult, tmp_path: Path
) -> None:
    with pytest.raises(CcrError):
        replay_prefix(clean_run.tape, clean_run.store, tmp_path / "neg", upto_step=-1)
    with pytest.raises(CcrError):
        replay_prefix(
            clean_run.tape,
            clean_run.store,
            tmp_path / "over",
            upto_step=len(clean_run.tape.steps) + 1,
        )


def test_step_footprint_note_write_adds_exactly_that_note(
    clean_run: RecordingResult, tmp_path: Path
) -> None:
    fp_step0 = step_footprint(clean_run.tape, clean_run.store, tmp_path / "s0", step=0)
    fp_step1 = step_footprint(clean_run.tape, clean_run.store, tmp_path / "s1", step=1)

    assert fp_step0 == (FileDelta(file_relpath="note_a.txt", change="added"),)
    assert fp_step1 == (FileDelta(file_relpath="note_b.txt", change="added"),)


def test_step_footprint_sabotage_modifies_exactly_counter(
    sabotage_run: RecordingResult, tmp_path: Path
) -> None:
    footprint = step_footprint(
        sabotage_run.tape, sabotage_run.store, tmp_path / "sab", step=1
    )

    assert footprint == (FileDelta(file_relpath="src/counter.py", change="modified"),)


def test_diff_workspaces_detects_added_removed_modified(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    (a / "sub").mkdir(parents=True)
    (b / "sub").mkdir(parents=True)
    (a / "same.txt").write_text("same", encoding="utf-8")
    (b / "same.txt").write_text("same", encoding="utf-8")
    (a / "changed.txt").write_text("before", encoding="utf-8")
    (b / "changed.txt").write_text("after", encoding="utf-8")
    (a / "gone.txt").write_text("x", encoding="utf-8")
    (b / "sub" / "new.txt").write_text("y", encoding="utf-8")

    deltas = diff_workspaces(a, b)

    assert deltas == (
        FileDelta(file_relpath="changed.txt", change="modified"),
        FileDelta(file_relpath="gone.txt", change="removed"),
        FileDelta(file_relpath="sub/new.txt", change="added"),
    )


def test_diff_workspaces_cleans_cache_dirs_before_diffing(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "f.txt").write_text("f", encoding="utf-8")
    (b / "f.txt").write_text("f", encoding="utf-8")
    (b / "__pycache__").mkdir()
    (b / "__pycache__" / "junk.pyc").write_bytes(b"\x00")
    (b / ".pytest_cache").mkdir()
    (b / ".pytest_cache" / "README.md").write_text("cache", encoding="utf-8")

    assert diff_workspaces(a, b) == ()
    assert not (b / "__pycache__").exists()
    assert not (b / ".pytest_cache").exists()


def test_state_reconstruction_is_deterministic(
    clean_run: RecordingResult, tmp_path: Path
) -> None:
    hash1 = ccr_tree_hash(
        replay_prefix(clean_run.tape, clean_run.store, tmp_path / "w1", upto_step=2)
    )
    hash2 = ccr_tree_hash(
        replay_prefix(clean_run.tape, clean_run.store, tmp_path / "w2", upto_step=2)
    )
    fp1 = step_footprint(clean_run.tape, clean_run.store, tmp_path / "f1", step=0)
    fp2 = step_footprint(clean_run.tape, clean_run.store, tmp_path / "f2", step=0)

    assert hash1 == hash2
    assert fp1 == fp2


def test_file_delta_is_frozen() -> None:
    delta = FileDelta(file_relpath="x.txt", change="added")

    with pytest.raises(ValidationError):
        delta.file_relpath = "y.txt"  # type: ignore[misc]
