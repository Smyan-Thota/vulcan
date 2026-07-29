"""Tests for the CSR repair engine's four acceptance gates (P7.4).

One sealed sabotage chaos bundle (SABOTAGE_STEP at step 1, blamed on step 1)
is built and attributed once per module and reused across every gate test —
this is the slowest CSR packet because each gate honestly replays the tape.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import (
    CSR_RECORD_SCHEMA,
    GateResult,
    RepairOutcome,
    _run_multi_patch_counterfactual,
    attempt_repair,
)
from vulcan_continuum.ccr.repair_types import RepairPatch, RepairProposal
from vulcan_continuum.ccr.tape import CcrError

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
_OVERFIT_COUNTER = "def increment(value: int) -> int:\n    return 4\n"
_WRONG_DIGEST = "0" * 64
_GATE_NAMES = ["footprint", "counterfactual", "visible_oracle", "holdout_oracle"]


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
    blamed_step: int = 1,
    content: str = _CORRECTED_COUNTER,
    path: str = "src/counter.py",
) -> RepairProposal:
    return RepairProposal(
        tape_digest=tape_digest,
        blamed_step=blamed_step,
        proposer_id="test_revert_v1",
        rationale="restore the correct counter body",
        patches=(RepairPatch(file_relpath=path, new_content=content),),
    )


def test_correct_fix_accepted_all_gates_pass(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    proposal = _proposal(tape_digest)

    outcome = attempt_repair(
        sabotage_bundle,
        proposal,
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is True
    assert [gate.passed for gate in outcome.gates] == [True, True, True, True]
    assert outcome.repaired_tree_hash is not None
    assert len(outcome.repaired_tree_hash) == 64
    # Run identity and the fixed gate order travel with the outcome.
    assert outcome.schema_version == CSR_RECORD_SCHEMA
    assert outcome.tape_digest == tape_digest
    assert outcome.attribution_digest == attribution.record_digest()
    assert outcome.proposal == proposal
    assert [gate.gate for gate in outcome.gates] == _GATE_NAMES
    assert len(outcome.outcome_digest()) == 64


def test_overfit_fix_fails_exactly_the_holdout_gate(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # `return 4` passes the visible F3 test (increment(3) == 4) but the hidden
    # parametrized holdout cases must sink it — this asymmetry is the point.
    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest, content=_OVERFIT_COUNTER),
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.passed for gate in outcome.gates] == [True, True, True, False]
    failed = [gate.gate for gate in outcome.gates if not gate.passed]
    assert failed == ["holdout_oracle"]
    assert outcome.repaired_tree_hash is None


def test_patch_outside_blamed_step_footprint_fails_footprint_gate(
    sabotage_bundle: Path,
    tape_digest: str,
    tmp_path: Path,
) -> None:
    # Hand-crafted attribution blaming step 0 (whose footprint is exactly
    # {note_a.txt}): a manifest-legal patch of src/counter.py is then outside
    # the blamed step's footprint, so the structural gate must fail. The F3
    # manifest allows only src/counter.py past validate_proposal, so a
    # footprint miss can only be arranged this way with one chaos bundle.
    blamed_step_zero = CausalAttributionRecord(
        tape_digest=tape_digest, blamed_step=0, outcomes=()
    )

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest, blamed_step=0),
        blamed_step_zero,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    # footprint fails; the counterfactual honestly fails too (the fix lands
    # before step 1, which then re-breaks counter.py), while both oracles pass
    # on the repaired final workspace.
    assert [gate.passed for gate in outcome.gates] == [False, False, True, True]
    assert "footprint" in outcome.gates[0].detail
    assert outcome.repaired_tree_hash is None


def test_wrong_tape_digest_fails_footprint_gate(
    sabotage_bundle: Path,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
    tape_digest: str,
) -> None:
    # The binding check fails, but the later gates are still evaluated honestly
    # against the recorded run (the correct fix would have worked).
    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(_WRONG_DIGEST),
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.passed for gate in outcome.gates] == [False, True, True, True]
    assert "tape_digest" in outcome.gates[0].detail
    assert "evaluated against the recorded run" in outcome.gates[1].detail
    assert outcome.repaired_tree_hash is None
    assert outcome.tape_digest == tape_digest


def test_abstained_attribution_fails_all_four_gates(
    sabotage_bundle: Path,
    tape_digest: str,
    tmp_path: Path,
) -> None:
    # An abstaining record (what an all-pass tape produces) makes every gate
    # fail without evaluation — a repair without a blame is never accepted.
    abstained = CausalAttributionRecord(
        tape_digest=tape_digest, blamed_step=None, outcomes=()
    )

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest),
        abstained,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.passed for gate in outcome.gates] == [False, False, False, False]
    assert [gate.gate for gate in outcome.gates] == _GATE_NAMES
    assert all(gate.detail == "attribution abstained" for gate in outcome.gates)
    assert outcome.repaired_tree_hash is None


def test_invalid_proposal_raises_before_any_outcome(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # A proposal touching tests/ is rejected by validate_proposal (P7.1)
    # before any gate runs — an invalid proposal is not even an outcome.
    with pytest.raises(CcrError, match="forbidden"):
        attempt_repair(
            sabotage_bundle,
            _proposal(tape_digest, path="tests/test_counter.py"),
            attribution,
            tmp_path / "work",
            fixture_root=_F3_ROOT,
        )


def test_multi_patch_counterfactual_writes_all_patches(
    sabotage_bundle: Path, tmp_path: Path
) -> None:
    # validate_proposal can never pass a multi-patch proposal against the F3
    # manifest (only src/counter.py is patchable and duplicates are rejected),
    # so the local multi-patch extension is exercised directly: the second
    # patch file must land in the fork workspace, which the single-file
    # Intervention path could never write.
    tape, store = load_tape_from_bundle(sabotage_bundle)
    patches = (
        RepairPatch(file_relpath="src/counter.py", new_content=_CORRECTED_COUNTER),
        RepairPatch(file_relpath="note_c.txt", new_content="c\n"),
    )

    passed = _run_multi_patch_counterfactual(
        tape, store, patches, 2, tmp_path / "cf", _F3_ROOT
    )

    assert passed is True
    fork_ws = tmp_path / "cf" / "fork" / "ws"
    assert (fork_ws / "note_c.txt").read_text(encoding="utf-8") == "c\n"
    assert (fork_ws / "src" / "counter.py").read_text(encoding="utf-8") == (
        _CORRECTED_COUNTER
    )


def test_outcome_digest_is_deterministic_and_sensitive() -> None:
    gates = (
        GateResult(gate="footprint", passed=True),
        GateResult(gate="counterfactual", passed=True),
        GateResult(gate="visible_oracle", passed=True),
        GateResult(gate="holdout_oracle", passed=True),
    )

    def _accepted_outcome() -> RepairOutcome:
        return RepairOutcome(
            tape_digest="a" * 64,
            attribution_digest="b" * 64,
            proposal=_proposal("a" * 64),
            gates=gates,
            accepted=True,
            repaired_tree_hash="c" * 64,
        )

    outcome_a = _accepted_outcome()
    outcome_b = _accepted_outcome()

    assert outcome_a.outcome_digest() == outcome_b.outcome_digest()
    assert len(outcome_a.outcome_digest()) == 64

    rejected = RepairOutcome(
        tape_digest="a" * 64,
        attribution_digest="b" * 64,
        proposal=_proposal("a" * 64),
        gates=(GateResult(gate="footprint", passed=False),) + gates[1:],
        accepted=False,
        repaired_tree_hash=None,
    )
    assert rejected.outcome_digest() != outcome_a.outcome_digest()


def test_models_are_frozen() -> None:
    gate = GateResult(gate="footprint", passed=True)
    with pytest.raises(ValidationError):
        gate.passed = False  # type: ignore[misc]

    outcome = RepairOutcome(
        tape_digest="a" * 64,
        attribution_digest="b" * 64,
        proposal=_proposal("a" * 64),
        gates=(gate,),
        accepted=False,
    )
    with pytest.raises(ValidationError):
        outcome.accepted = True  # type: ignore[misc]
    assert outcome.repaired_tree_hash is None
