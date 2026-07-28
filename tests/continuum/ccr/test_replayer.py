"""Tests for the CCR replayer (P1.4)."""

from __future__ import annotations

from pathlib import Path

from vulcan_continuum.ccr.recorder import record_fixture_run
from vulcan_continuum.ccr.replayer import ReplayMismatch, replay_tape

_HEX_ALT_A = "0" * 64
_HEX_ALT_B = "1" * 64


def _record_f3(tmp_path: Path):
    result = record_fixture_run("f3", tmp_path / "bundle")
    return result.tape, result.store


def test_replay_faithful_returns_empty(tmp_path: Path) -> None:
    tape, store = _record_f3(tmp_path)

    mismatches = replay_tape(tape, store, tmp_path / "replay")

    assert mismatches == []


def test_replay_detects_flipped_exit_code(tmp_path: Path) -> None:
    tape, store = _record_f3(tmp_path)
    recorded_step = tape.steps[0]
    flipped_exit = 0 if recorded_step.exit_code != 0 else 1
    flipped_step = recorded_step.model_copy(update={"exit_code": flipped_exit})
    flipped_tape = tape.model_copy(update={"steps": (flipped_step,)})

    mismatches = replay_tape(flipped_tape, store, tmp_path / "replay")

    assert len(mismatches) == 1
    m = mismatches[0]
    assert isinstance(m, ReplayMismatch)
    assert m.step_seq == 0
    assert m.field == "exit_code"
    assert m.expected == str(flipped_exit)
    assert m.actual == str(recorded_step.exit_code)


def test_replay_detects_flipped_final_tree_hash(tmp_path: Path) -> None:
    tape, store = _record_f3(tmp_path)
    real_final = tape.final_tree_hash
    flipped = _HEX_ALT_A if real_final != _HEX_ALT_A else _HEX_ALT_B
    flipped_step = tape.steps[-1].model_copy(update={"post_tree_hash": flipped})
    flipped_tape = tape.model_copy(
        update={"final_tree_hash": flipped, "steps": (flipped_step,)}
    )

    mismatches = replay_tape(flipped_tape, store, tmp_path / "replay")

    fields = [(m.step_seq, m.field) for m in mismatches]
    assert (None, "final_tree_hash") in fields
    final_m = next(m for m in mismatches if m.field == "final_tree_hash")
    assert final_m.expected == flipped
    assert final_m.actual == real_final


def test_replay_detects_flipped_stdout_digest(tmp_path: Path) -> None:
    tape, store = _record_f3(tmp_path)
    recorded_step = tape.steps[0]
    real = recorded_step.stdout_digest
    flipped = _HEX_ALT_A if real != _HEX_ALT_A else _HEX_ALT_B
    flipped_step = recorded_step.model_copy(update={"stdout_digest": flipped})
    flipped_tape = tape.model_copy(update={"steps": (flipped_step,)})

    mismatches = replay_tape(flipped_tape, store, tmp_path / "replay")

    fields = [(m.step_seq, m.field) for m in mismatches]
    assert (0, "stdout_digest") in fields
    stdout_m = next(m for m in mismatches if m.field == "stdout_digest")
    assert stdout_m.expected == flipped
    assert stdout_m.actual == real


def test_replay_twice_yields_identical_results(tmp_path: Path) -> None:
    tape, store = _record_f3(tmp_path)

    first = replay_tape(tape, store, tmp_path / "replay1")
    second = replay_tape(tape, store, tmp_path / "replay2")

    assert first == second
    assert first == []


def test_replay_mismatch_is_frozen(tmp_path: Path) -> None:
    m = ReplayMismatch(step_seq=None, field="final_tree_hash", expected="a", actual="b")
    from pydantic import ValidationError

    try:
        m.field = "exit_code"  # type: ignore[misc]
    except ValidationError:
        return
    raise AssertionError("ReplayMismatch should be frozen")
