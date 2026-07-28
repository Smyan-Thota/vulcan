"""Tests for the CCR counterfactual fork engine (P3.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.ccr.fork_engine import (
    CounterfactualOutcome,
    run_counterfactual,
    run_oracle,
)
from vulcan_continuum.ccr.interventions import Intervention
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle, seal_tape_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT, record_fixture_run
from vulcan_continuum.ccr.tape import CcrError

_CORRECTED_COUNTER = (
    '"""Counter with intentional off-by-one bug."""\n'
    "\n"
    "\n"
    "def increment(value: int) -> int:\n"
    "    return value + 1\n"
)

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"


def _record_and_seal(tmp_path: Path) -> Path:
    result = record_fixture_run("f3", tmp_path / "bundle")
    seal_tape_bundle(result.tape, tmp_path / "bundle")
    return tmp_path / "bundle"


def test_run_oracle_on_buggy_workspace_is_false(tmp_path: Path) -> None:
    bundle = _record_and_seal(tmp_path)
    tape, store = load_tape_from_bundle(bundle)

    ws = tmp_path / "baseline" / "ws"
    from vulcan_continuum.ccr.snapshot import restore_workspace

    restore_workspace(store, tape.initial_snapshot_digest, ws)

    assert run_oracle(_F3_ROOT, ws) is False


def test_patch_fixing_bug_flips_outcome_to_pass(tmp_path: Path) -> None:
    bundle = _record_and_seal(tmp_path)
    iv = Intervention(
        target_step=0,
        kind="patch_file_before_step",
        file_relpath="src/counter.py",
        file_content=_CORRECTED_COUNTER,
    )

    outcome = run_counterfactual(
        bundle, iv, tmp_path / "work", fixture_root=_F3_ROOT
    )

    assert isinstance(outcome, CounterfactualOutcome)
    assert outcome.baseline_oracle_passed is False
    assert outcome.counterfactual_oracle_passed is True
    assert outcome.outcome_flipped is True


def test_replace_command_skipping_pytest_keeps_bug(tmp_path: Path) -> None:
    bundle = _record_and_seal(tmp_path)
    iv = Intervention(
        target_step=0,
        kind="replace_command",
        replacement_command="true",
    )

    outcome = run_counterfactual(
        bundle, iv, tmp_path / "work", fixture_root=_F3_ROOT
    )

    assert outcome.baseline_oracle_passed is False
    assert outcome.counterfactual_oracle_passed is False
    assert outcome.outcome_flipped is False


def test_fork_payload_records_intervention_and_parent_ids(tmp_path: Path) -> None:
    bundle = _record_and_seal(tmp_path)
    tape, _store = load_tape_from_bundle(bundle)
    iv = Intervention(
        target_step=0,
        kind="patch_file_before_step",
        file_relpath="src/counter.py",
        file_content=_CORRECTED_COUNTER,
    )

    outcome = run_counterfactual(
        bundle, iv, tmp_path / "work", fixture_root=_F3_ROOT
    )

    payload = outcome.fork_payload
    assert payload["parent_run_id"] == f"ccr-{tape.tape_digest()[:12]}"
    assert payload["parent_trial_id"] == f"ccr-{tape.fixture_id}"
    assert payload["fork_run_id"] == (
        f"fork-{tape.tape_digest()[:8]}-{iv.target_step}"
    )
    assert payload["divergent_inputs"] == [iv.model_dump(mode="json")]
    assert "rpl004_divergent_input_recorded" in payload["audit"]


def test_intervention_target_out_of_range_raises_ccr_error(tmp_path: Path) -> None:
    bundle = _record_and_seal(tmp_path)
    iv = Intervention(
        target_step=5,
        kind="replace_command",
        replacement_command="true",
    )

    with pytest.raises(CcrError):
        run_counterfactual(bundle, iv, tmp_path / "work", fixture_root=_F3_ROOT)


def test_counterfactual_outcome_is_frozen(tmp_path: Path) -> None:
    bundle = _record_and_seal(tmp_path)
    iv = Intervention(
        target_step=0,
        kind="replace_command",
        replacement_command="true",
    )
    outcome = run_counterfactual(
        bundle, iv, tmp_path / "work", fixture_root=_F3_ROOT
    )

    from pydantic import ValidationError

    try:
        outcome.outcome_flipped = True  # type: ignore[misc]
    except ValidationError:
        return
    raise AssertionError("CounterfactualOutcome should be frozen")
