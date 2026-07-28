"""Tests for the CCR tape data models (P1.1)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr import (
    CCR_TAPE_SCHEMA,
    CcrError,
    TapeStep,
    WorldTape,
    normalize_output,
)

_HEX = "a" * 64
_HEX_A = "a" * 64
_HEX_B = "b" * 64
_HEX_C = "c" * 64
_HEX_D = "d" * 64
_HEX_E = "e" * 64
_HEX_F = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


def _two_step_tape() -> WorldTape:
    step0 = TapeStep(
        sequence_no=0,
        kind="command",
        command="uv run pytest -q",
        cwd_relpath=".",
        exit_code=1,
        stdout_digest=_HEX,
        stderr_digest=_HEX_B,
        pre_tree_hash=_HEX_C,
        post_tree_hash=_HEX_D,
    )
    step1 = TapeStep(
        sequence_no=1,
        kind="command",
        command="uv run pytest -q tests/continuum/ccr",
        cwd_relpath=".",
        exit_code=0,
        stdout_digest=_HEX_E,
        stderr_digest=_HEX_F,
        pre_tree_hash=_HEX_D,
        post_tree_hash=_HEX_A,  # placeholder, replaced below
    )
    step1 = step1.model_copy(update={"post_tree_hash": _HEX_A})
    return WorldTape(
        fixture_id="f3_test_failure_v1",
        seed=3,
        initial_snapshot_digest=_HEX,
        initial_tree_hash=_HEX_C,
        final_tree_hash=step1.post_tree_hash,
        steps=(step0, step1),
    )


def test_normalize_output_strips_durations():
    assert normalize_output("1 failed in 0.03s") == "1 failed in X.XXs"


def test_normalize_output_leaves_other_text():
    assert normalize_output("no durations here") == "no durations here"
    assert normalize_output("exit 0") == "exit 0"


def test_normalize_output_multiple_durations():
    assert normalize_output("0.03s and 1.50s") == "X.XXs and X.XXs"


def test_world_tape_schema_version_default():
    tape = _two_step_tape()
    assert tape.schema_version == CCR_TAPE_SCHEMA
    assert tape.schema_version == "vulcan_continuum.ccr.world_tape.v1"


def test_tape_digest_is_stable():
    tape1 = _two_step_tape()
    tape2 = _two_step_tape()
    assert tape1.tape_digest() == tape2.tape_digest()


def test_tape_digest_changes_on_field_change():
    tape1 = _two_step_tape()
    tape2 = tape1.model_copy(update={"seed": 4})
    assert tape1.tape_digest() != tape2.tape_digest()


def test_tape_digest_changes_on_step_change():
    tape1 = _two_step_tape()
    new_step1 = tape1.steps[1].model_copy(update={"exit_code": 1})
    tape2 = tape1.model_copy(update={"steps": (tape1.steps[0], new_step1)})
    assert tape1.tape_digest() != tape2.tape_digest()


def test_tape_digest_changes_on_fixture_id():
    tape1 = _two_step_tape()
    tape2 = tape1.model_copy(update={"fixture_id": "f2_state_drift_v1"})
    assert tape1.tape_digest() != tape2.tape_digest()


def test_tape_is_frozen():
    tape = _two_step_tape()
    with pytest.raises(ValidationError):
        tape.fixture_id = "other"  # type: ignore[misc]


def test_tape_step_is_frozen():
    step = TapeStep(
        sequence_no=0,
        kind="command",
        command="echo hi",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX,
        post_tree_hash=_HEX,
    )
    with pytest.raises(ValidationError):
        step.command = "echo bye"  # type: ignore[misc]


def test_valid_two_step_tape_constructs():
    tape = _two_step_tape()
    assert len(tape.steps) == 2
    assert tape.steps[0].sequence_no == 0
    assert tape.steps[1].sequence_no == 1


def test_empty_steps_allowed():
    tape = WorldTape(
        fixture_id="f3_test_failure_v1",
        seed=3,
        initial_snapshot_digest=_HEX,
        initial_tree_hash=_HEX_C,
        final_tree_hash=_HEX_A,
        steps=(),
    )
    assert tape.steps == ()
    assert tape.tape_digest() == tape.tape_digest()


def test_reject_non_consecutive_sequence_no():
    step0 = TapeStep(
        sequence_no=0,
        kind="command",
        command="echo a",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_C,
        post_tree_hash=_HEX_D,
    )
    step2 = TapeStep(
        sequence_no=2,
        kind="command",
        command="echo b",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_D,
        post_tree_hash=_HEX_A,
    )
    with pytest.raises(ValidationError) as exc:
        WorldTape(
            fixture_id="f3_test_failure_v1",
            seed=3,
            initial_snapshot_digest=_HEX,
            initial_tree_hash=_HEX_C,
            final_tree_hash=_HEX_A,
            steps=(step0, step2),
        )
    assert "sequence_no" in str(exc.value).lower() or "consecutive" in str(exc.value).lower()


def test_reject_sequence_not_starting_at_zero():
    step1 = TapeStep(
        sequence_no=1,
        kind="command",
        command="echo a",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_C,
        post_tree_hash=_HEX_A,
    )
    with pytest.raises(ValidationError):
        WorldTape(
            fixture_id="f3_test_failure_v1",
            seed=3,
            initial_snapshot_digest=_HEX,
            initial_tree_hash=_HEX_C,
            final_tree_hash=_HEX_A,
            steps=(step1,),
        )


def test_reject_initial_hash_mismatch():
    step0 = TapeStep(
        sequence_no=0,
        kind="command",
        command="echo a",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_D,  # != initial_tree_hash
        post_tree_hash=_HEX_A,
    )
    with pytest.raises(ValidationError):
        WorldTape(
            fixture_id="f3_test_failure_v1",
            seed=3,
            initial_snapshot_digest=_HEX,
            initial_tree_hash=_HEX_C,
            final_tree_hash=_HEX_A,
            steps=(step0,),
        )


def test_reject_final_hash_mismatch():
    step0 = TapeStep(
        sequence_no=0,
        kind="command",
        command="echo a",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_C,
        post_tree_hash=_HEX_D,  # != final_tree_hash
    )
    with pytest.raises(ValidationError):
        WorldTape(
            fixture_id="f3_test_failure_v1",
            seed=3,
            initial_snapshot_digest=_HEX,
            initial_tree_hash=_HEX_C,
            final_tree_hash=_HEX_A,
            steps=(step0,),
        )


def test_reject_bad_hex_stdout_digest():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=0,
            kind="command",
            command="echo a",
            exit_code=0,
            stdout_digest="not-hex",
            stderr_digest=_HEX,
            pre_tree_hash=_HEX,
            post_tree_hash=_HEX,
        )


def test_reject_bad_hex_tree_hash():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=0,
            kind="command",
            command="echo a",
            exit_code=0,
            stdout_digest=_HEX,
            stderr_digest=_HEX,
            pre_tree_hash="ZZ" * 32,
            post_tree_hash=_HEX,
        )


def test_reject_uppercase_hex():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=0,
            kind="command",
            command="echo a",
            exit_code=0,
            stdout_digest="A" * 64,
            stderr_digest=_HEX,
            pre_tree_hash=_HEX,
            post_tree_hash=_HEX,
        )


def test_reject_short_hex():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=0,
            kind="command",
            command="echo a",
            exit_code=0,
            stdout_digest="a" * 63,
            stderr_digest=_HEX,
            pre_tree_hash=_HEX,
            post_tree_hash=_HEX,
        )


def test_reject_bad_hex_in_world_tape():
    with pytest.raises(ValidationError):
        WorldTape(
            fixture_id="f3_test_failure_v1",
            seed=3,
            initial_snapshot_digest="bad",
            initial_tree_hash=_HEX_C,
            final_tree_hash=_HEX_A,
            steps=(),
        )


def test_reject_empty_command():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=0,
            kind="command",
            command="",
            exit_code=0,
            stdout_digest=_HEX,
            stderr_digest=_HEX,
            pre_tree_hash=_HEX,
            post_tree_hash=_HEX,
        )


def test_reject_whitespace_command():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=0,
            kind="command",
            command="   ",
            exit_code=0,
            stdout_digest=_HEX,
            stderr_digest=_HEX,
            pre_tree_hash=_HEX,
            post_tree_hash=_HEX,
        )


def test_reject_negative_sequence_no():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=-1,
            kind="command",
            command="echo a",
            exit_code=0,
            stdout_digest=_HEX,
            stderr_digest=_HEX,
            pre_tree_hash=_HEX,
            post_tree_hash=_HEX,
        )


def test_reject_wrong_kind():
    with pytest.raises(ValidationError):
        TapeStep(
            sequence_no=0,
            kind="observation",  # only "command" allowed in v1
            command="echo a",
            exit_code=0,
            stdout_digest=_HEX,
            stderr_digest=_HEX,
            pre_tree_hash=_HEX,
            post_tree_hash=_HEX,
        )


def test_ccr_error_is_value_error():
    assert issubclass(CcrError, ValueError)
