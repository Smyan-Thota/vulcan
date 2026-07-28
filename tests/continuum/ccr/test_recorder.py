"""Tests for the CCR recorder (P1.3)."""

from __future__ import annotations

from pathlib import Path

from vulcan_continuum.ccr.recorder import (
    RecordingResult,
    record_fixture_run,
    record_scripted_run,
)

_CORRECTED_COUNTER = (
    '"""Counter with intentional off-by-one bug."""\n'
    "\n"
    "\n"
    "def increment(value: int) -> int:\n"
    "    return value + 1\n"
)


def test_record_fixture_run_f3_produces_one_failing_step(tmp_path: Path) -> None:
    result = record_fixture_run("f3", tmp_path / "bundle_a")

    assert isinstance(result, RecordingResult)
    tape = result.tape
    assert tape.fixture_id == "f3_test_failure_v1"
    assert tape.seed == 3
    assert len(tape.steps) == 1
    step = tape.steps[0]
    assert step.exit_code != 0
    assert tape.initial_tree_hash != ""
    assert step.pre_tree_hash == tape.initial_tree_hash
    assert step.post_tree_hash == tape.final_tree_hash
    assert (tmp_path / "bundle_a" / "artifacts").is_dir()


def test_record_fixture_run_is_deterministic_across_bundles(tmp_path: Path) -> None:
    a = record_fixture_run("f3", tmp_path / "bundle_a")
    b = record_fixture_run("f3", tmp_path / "bundle_b")

    assert a.tape.tape_digest() == b.tape.tape_digest()


def test_record_scripted_run_with_corrected_patch_passes(tmp_path: Path) -> None:
    result = record_scripted_run(
        "f3",
        tmp_path / "bundle_fixed",
        script=["PYTHONPATH=src python -m pytest -q tests/test_counter.py"],
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )

    tape = result.tape
    assert len(tape.steps) == 1
    assert tape.steps[0].exit_code == 0
    assert tape.steps[0].pre_tree_hash == tape.initial_tree_hash
    assert tape.steps[0].post_tree_hash == tape.final_tree_hash


def test_record_scripted_run_stores_normalized_output_matching_digest(
    tmp_path: Path,
) -> None:
    result = record_scripted_run(
        "f3",
        tmp_path / "bundle_fixed",
        script=["PYTHONPATH=src python -m pytest -q tests/test_counter.py"],
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )

    step = result.tape.steps[0]
    stored_stdout = result.store.get_text(step.stdout_digest)
    stored_stderr = result.store.get_text(step.stderr_digest)
    assert "X.XXs" in stored_stdout or "X.XXs" in stored_stderr or stored_stdout == ""
