"""Tests for the CCR intervention model (P3.1).

An Intervention is a typed description of "change one thing at step k" for the
counterfactual fork engine. ``plan_steps`` is the pure planner that turns an
intervention into a list of (command, marker) tuples over a tape's steps.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr import CcrError, TapeStep, WorldTape
from vulcan_continuum.ccr.interventions import Intervention, plan_steps

_HEX = "a" * 64
_HEX_A = "a" * 64
_HEX_B = "b" * 64
_HEX_C = "c" * 64
_HEX_D = "d" * 64
_HEX_E = "e" * 64
_HEX_F = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


def _three_step_tape() -> WorldTape:
    step0 = TapeStep(
        sequence_no=0,
        kind="command",
        command="echo zero",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_C,
        post_tree_hash=_HEX_D,
    )
    step1 = TapeStep(
        sequence_no=1,
        kind="command",
        command="echo one",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_D,
        post_tree_hash=_HEX_E,
    )
    step2 = TapeStep(
        sequence_no=2,
        kind="command",
        command="echo two",
        exit_code=0,
        stdout_digest=_HEX,
        stderr_digest=_HEX,
        pre_tree_hash=_HEX_E,
        post_tree_hash=_HEX_A,
    )
    return WorldTape(
        fixture_id="f3_test_failure_v1",
        seed=3,
        initial_snapshot_digest=_HEX,
        initial_tree_hash=_HEX_C,
        final_tree_hash=_HEX_A,
        steps=(step0, step1, step2),
    )


# --- model construction ---------------------------------------------------


def test_drop_step_constructs_with_optionals_none():
    iv = Intervention(target_step=1, kind="drop_step")
    assert iv.target_step == 1
    assert iv.kind == "drop_step"
    assert iv.replacement_command is None
    assert iv.file_relpath is None
    assert iv.file_content is None


def test_replace_command_constructs():
    iv = Intervention(
        target_step=1,
        kind="replace_command",
        replacement_command="echo swapped",
    )
    assert iv.replacement_command == "echo swapped"


def test_patch_file_before_step_constructs():
    iv = Intervention(
        target_step=1,
        kind="patch_file_before_step",
        file_relpath="src/mod.py",
        file_content="print('hi')\n",
    )
    assert iv.file_relpath == "src/mod.py"
    assert iv.file_content == "print('hi')\n"


def test_intervention_is_frozen():
    iv = Intervention(target_step=0, kind="drop_step")
    with pytest.raises(ValidationError):
        iv.target_step = 2  # type: ignore[misc]


def test_reject_negative_target_step():
    with pytest.raises(ValidationError):
        Intervention(target_step=-1, kind="drop_step")


def test_reject_unknown_kind():
    with pytest.raises(ValidationError):
        Intervention(target_step=0, kind="nope")  # type: ignore[arg-type]


# --- iff validator rules ---------------------------------------------------


def test_reject_replacement_command_on_drop_step():
    with pytest.raises(ValidationError):
        Intervention(
            target_step=0,
            kind="drop_step",
            replacement_command="echo leak",
        )


def test_reject_file_fields_on_drop_step():
    with pytest.raises(ValidationError):
        Intervention(
            target_step=0,
            kind="drop_step",
            file_relpath="src/mod.py",
            file_content="x",
        )


def test_reject_replace_command_without_replacement_command():
    with pytest.raises(ValidationError):
        Intervention(target_step=0, kind="replace_command")


def test_reject_replace_command_with_file_fields():
    with pytest.raises(ValidationError):
        Intervention(
            target_step=0,
            kind="replace_command",
            replacement_command="echo x",
            file_relpath="src/mod.py",
            file_content="x",
        )


def test_reject_patch_without_file_relpath():
    with pytest.raises(ValidationError):
        Intervention(
            target_step=0,
            kind="patch_file_before_step",
            file_content="x",
        )


def test_reject_patch_without_file_content():
    with pytest.raises(ValidationError):
        Intervention(
            target_step=0,
            kind="patch_file_before_step",
            file_relpath="src/mod.py",
        )


def test_reject_patch_with_replacement_command():
    with pytest.raises(ValidationError):
        Intervention(
            target_step=0,
            kind="patch_file_before_step",
            file_relpath="src/mod.py",
            file_content="x",
            replacement_command="echo leak",
        )


# --- plan_steps ------------------------------------------------------------


def test_plan_steps_drop_shortens_and_omits_k():
    tape = _three_step_tape()
    iv = Intervention(target_step=1, kind="drop_step")
    plan = plan_steps(tape, iv)
    assert plan == [
        ("echo zero", None),
        ("echo two", None),
    ]
    assert len(plan) == len(tape.steps) - 1


def test_plan_steps_drop_first():
    tape = _three_step_tape()
    iv = Intervention(target_step=0, kind="drop_step")
    assert plan_steps(tape, iv) == [
        ("echo one", None),
        ("echo two", None),
    ]


def test_plan_steps_drop_last():
    tape = _three_step_tape()
    iv = Intervention(target_step=2, kind="drop_step")
    assert plan_steps(tape, iv) == [
        ("echo zero", None),
        ("echo one", None),
    ]


def test_plan_steps_replace_swaps_exactly_one():
    tape = _three_step_tape()
    iv = Intervention(
        target_step=1,
        kind="replace_command",
        replacement_command="echo swapped",
    )
    plan = plan_steps(tape, iv)
    assert plan == [
        ("echo zero", None),
        ("echo swapped", None),
        ("echo two", None),
    ]
    assert len(plan) == len(tape.steps)


def test_plan_steps_patch_marks_exactly_one():
    tape = _three_step_tape()
    iv = Intervention(
        target_step=1,
        kind="patch_file_before_step",
        file_relpath="src/mod.py",
        file_content="print('hi')\n",
    )
    plan = plan_steps(tape, iv)
    assert plan == [
        ("echo zero", None),
        ("echo one", "patch"),
        ("echo two", None),
    ]
    assert len(plan) == len(tape.steps)


def test_plan_steps_patch_keeps_recorded_command():
    tape = _three_step_tape()
    iv = Intervention(
        target_step=0,
        kind="patch_file_before_step",
        file_relpath="README.md",
        file_content="# patched\n",
    )
    assert plan_steps(tape, iv)[0] == ("echo zero", "patch")


def test_plan_steps_target_out_of_range_raises_ccr_error():
    tape = _three_step_tape()
    iv = Intervention(target_step=3, kind="drop_step")
    with pytest.raises(CcrError):
        plan_steps(tape, iv)


def test_plan_steps_target_equal_to_len_raises_ccr_error():
    tape = _three_step_tape()
    iv = Intervention(target_step=len(tape.steps), kind="drop_step")
    with pytest.raises(CcrError):
        plan_steps(tape, iv)


def test_plan_steps_is_pure_does_not_mutate_tape():
    tape = _three_step_tape()
    original = tape.model_dump()
    iv = Intervention(target_step=1, kind="drop_step")
    plan_steps(tape, iv)
    assert tape.model_dump() == original
