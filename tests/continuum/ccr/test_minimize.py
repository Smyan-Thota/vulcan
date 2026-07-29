"""Tests for the ddmin patch minimizer (P8.2).

One sealed sabotage chaos bundle (SABOTAGE_STEP at step 1, blamed on step 1)
plus its drop-attribution are built once per module and reused. The padded
proposal adds a gratuitous leading comment line to the correct counter body so
``difflib`` produces two non-equal hunk runs; classic ddmin must drop the
comment hunk and keep the repair accepted through all four gates.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.minimize import (
    MinimizationResult,
    apply_hunks,
    minimize_proposal,
    split_hunks,
)
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import RepairPatch, RepairProposal

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
# Correct body preceded by a gratuitous comment line. Against the buggy 2-line
# failed-final counter.py this yields two non-equal difflib runs (insert the
# comment, keep the def line equal, replace the return line): the comment is
# hunk 0 and the fix is hunk 1, so ddmin can drop the comment.
_PADDED_COUNTER = "# repaired by campaign\ndef increment(value: int) -> int:\n    return value + 1\n"
_PROPOSER_ID = "test_minimize_v1"


@pytest.fixture(scope="module")
def sabotage_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The ONE chaos bundle for this module: SABOTAGE_STEP at step 1."""
    bundle_dir = tmp_path_factory.mktemp("sabotage_bundle")
    build_chaos_run(
        "f3",
        bundle_dir,
        operator=ChaosOperator.SABOTAGE_STEP,
        target_step=1,
        seed=0,
    )
    return bundle_dir


@pytest.fixture(scope="module")
def tape_digest(sabotage_bundle: Path) -> str:
    tape, _store = load_tape_from_bundle(sabotage_bundle)
    return tape.tape_digest()


@pytest.fixture(scope="module")
def attribution(
    sabotage_bundle: Path, tmp_path_factory: pytest.TempPathFactory
) -> CausalAttributionRecord:
    """Drop-attribution over the chaos bundle, computed once; blames step 1."""
    record = attribute_by_drop(
        sabotage_bundle,
        tmp_path_factory.mktemp("attribution_work"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step == 1
    return record


def _proposal(
    tape_digest: str,
    *,
    content: str = _CORRECTED_COUNTER,
    blamed_step: int = 1,
    patches: tuple[RepairPatch, ...] | None = None,
) -> RepairProposal:
    return RepairProposal(
        tape_digest=tape_digest,
        blamed_step=blamed_step,
        proposer_id=_PROPOSER_ID,
        rationale="restore the correct counter body",
        patches=patches
        if patches is not None
        else (RepairPatch(file_relpath="src/counter.py", new_content=content),),
    )


def test_split_and_apply_roundtrip() -> None:
    # The failed-final counter.py is the buggy 2-line body; the padded proposal
    # prepends a comment line. difflib must surface exactly two non-equal runs.
    old = "def increment(value: int) -> int:\n    return value\n"
    new = _PADDED_COUNTER
    hunks = split_hunks(old, new)
    assert len(hunks) == 2

    # Selecting every hunk reconstructs the proposal content byte-for-byte.
    assert apply_hunks(old, hunks, [True, True]) == new
    # Dropping the comment hunk (hunk 0) leaves exactly the correct body.
    assert apply_hunks(old, hunks, [False, True]) == _CORRECTED_COUNTER
    # Dropping the fix hunk (hunk 1) leaves the comment over the buggy body.
    assert apply_hunks(old, hunks, [True, False]) == "# repaired by campaign\ndef increment(value: int) -> int:\n    return value\n"


def test_padded_proposal_minimizes_to_one_hunk_and_still_accepted(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    proposal = _proposal(tape_digest, content=_PADDED_COUNTER)

    result = minimize_proposal(
        sabotage_bundle,
        proposal,
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert result.original_hunks == 2
    assert result.kept_hunks == 1
    # At least the initial validation plus one ddmin reduction.
    assert result.trials == 2

    # The minimized proposal is still accepted through all four gates.
    outcome = attempt_repair(
        sabotage_bundle,
        result.minimized,
        attribution,
        tmp_path / "verify",
        fixture_root=_F3_ROOT,
    )
    assert outcome.accepted is True
    assert [gate.passed for gate in outcome.gates] == [True, True, True, True]
    # The surviving patch is exactly the corrected counter body.
    assert result.minimized.patches[0].new_content == _CORRECTED_COUNTER
    # Non-patch fields carry over; rationale is annotated.
    assert result.minimized.tape_digest == tape_digest
    assert result.minimized.blamed_step == 1
    assert result.minimized.proposer_id == _PROPOSER_ID
    assert "minimized: kept 1/2 hunks" in result.minimized.rationale


def test_already_minimal_proposal_stays_one_hunk(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # The correct body alone is a single replace hunk; nothing to drop.
    proposal = _proposal(tape_digest, content=_CORRECTED_COUNTER)

    result = minimize_proposal(
        sabotage_bundle,
        proposal,
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert result.original_hunks == 1
    assert result.kept_hunks == 1
    # Only the initial validation runs; the ddmin loop never enters (n == 1).
    assert result.trials == 1
    assert result.minimized.patches[0].new_content == _CORRECTED_COUNTER


def test_max_trials_one_stops_early_and_leaves_proposal_unchanged(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    proposal = _proposal(tape_digest, content=_PADDED_COUNTER)

    result = minimize_proposal(
        sabotage_bundle,
        proposal,
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
        max_trials=1,
    )

    # The single allowed trial is the initial validation; no ddmin reduction.
    assert result.trials == 1
    assert result.original_hunks == 2
    assert result.kept_hunks == 2
    assert result.minimized == proposal


def test_multi_patch_proposal_passes_through_unchanged(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # v1 only minimizes single-patch proposals; a two-patch proposal is returned
    # verbatim with kept == original and no attempt_repair evaluations spent.
    multi = _proposal(
        tape_digest,
        patches=(
            RepairPatch(file_relpath="src/counter.py", new_content=_CORRECTED_COUNTER),
            RepairPatch(file_relpath="note_c.txt", new_content="c\n"),
        ),
    )

    result = minimize_proposal(
        sabotage_bundle,
        multi,
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert result.minimized == multi
    assert result.kept_hunks == result.original_hunks
    assert result.trials == 0


def test_minimization_is_deterministic(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    proposal = _proposal(tape_digest, content=_PADDED_COUNTER)

    first = minimize_proposal(
        sabotage_bundle,
        proposal,
        attribution,
        tmp_path / "work_a",
        fixture_root=_F3_ROOT,
    )
    second = minimize_proposal(
        sabotage_bundle,
        proposal,
        attribution,
        tmp_path / "work_b",
        fixture_root=_F3_ROOT,
    )

    assert first.kept_hunks == second.kept_hunks
    assert first.original_hunks == second.original_hunks
    assert first.trials == second.trials
    assert first.minimized.proposal_digest() == second.minimized.proposal_digest()


def test_non_accepted_proposal_returned_unchanged(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # An overfit body (`return 4`) passes the visible oracle but sinks the
    # hidden holdout oracle, so it is NOT accepted; the minimizer must refuse
    # to minimize a non-accepted proposal and return it unchanged.
    overfit = "def increment(value: int) -> int:\n    return 4\n"
    proposal = _proposal(tape_digest, content=overfit)

    result = minimize_proposal(
        sabotage_bundle,
        proposal,
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert result.kept_hunks == result.original_hunks
    assert result.minimized == proposal
    # The initial validation trial was spent discovering the non-acceptance.
    assert result.trials >= 1
