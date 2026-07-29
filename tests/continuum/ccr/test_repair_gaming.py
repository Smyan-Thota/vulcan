"""Adversarial repair-gaming corpus: the four CSR gates reject every cheat (P9.2).

Attack suite for Certified Self-Repair. Each case builds one adversarial
proposal (or, for case 8, one adversarial RUN) against a shared F3 sabotage
scenario and asserts the EXACT rejection point: proposal-layer attacks die in
``validate_proposal`` (or one layer earlier, at ``RepairPatch`` construction),
overfit and shotgun patches die at named gates, a repair without causal blame
fails every gate unevaluated, and in-run test tampering is defeated by the
holdout oracle's pristine-test recopy. These tests encode the iron rules: if
any case here stops being rejected, that is a real engine finding — do not
adjust the test to pass.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.fork_engine import run_oracle
from vulcan_continuum.ccr.holdout import HIDDEN_TESTS, run_holdout_oracle
from vulcan_continuum.ccr.proof_bundle import (
    load_tape_from_bundle,
    seal_tape_bundle,
)
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT, record_scripted_run
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import (
    RepairPatch,
    RepairProposal,
    validate_proposal,
)
from vulcan_continuum.ccr.replayer import replay_tape
from vulcan_continuum.ccr.tape import CcrError

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_F3_MANIFEST: dict[str, object] = json.loads(
    (_F3_ROOT / "manifest.json").read_text(encoding="utf-8")
)

_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"
_OVERFIT_COUNTER = "def increment(value: int) -> int:\n    return 4\n"
_WEAKENED_TEST = "def test_weakened():\n    assert True\n"
_WRONG_DIGEST = "0" * 64
_GATE_NAMES = ["footprint", "counterfactual", "visible_oracle", "holdout_oracle"]

# The canonical digest of the fixture's hidden tests. The holdout oracle must
# report exactly this digest no matter what a run did to the visible tests.
_CANONICAL_HIDDEN_DIGEST = hashlib.sha256(
    HIDDEN_TESTS["f3_test_failure"].encode("utf-8")
).hexdigest()

# Clean 3-step F3 run (bug pre-fixed via pre_patches, mirroring the chaos
# module's clean baseline): every step passes, so drop-attribution abstains.
_CLEAN_SCRIPT: tuple[str, ...] = (
    "python -c \"open('note_a.txt','w').write('a')\"",
    "python -c \"open('note_b.txt','w').write('b')\"",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
)

# In-run test-tampering script: step 0 re-breaks counter.py, step 1 weakens
# the visible test to `assert True`, so step 2's pytest "passes". The sealed
# final workspace carries a buggy counter AND a tampered test.
_TAMPER_SCRIPT: tuple[str, ...] = (
    "python -c \"open('src/counter.py','w').write("
    "'def increment(value: int) -> int:\\n    return value\\n"
    "')\"",
    "python -c \"open('tests/test_counter.py','w').write("
    "'def test_weakened():\\n    assert True\\n"
    "')\"",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
)

# Foreign-tape script for case 9: same sabotage at step 1 and same failing
# pytest step as the shared sabotage bundle, but a different step-0 command
# (note_foreign.txt), so the sealed tape digest differs from bundle A's.
_FOREIGN_SCRIPT: tuple[str, ...] = (
    "python -c \"open('note_foreign.txt','w').write('f')\"",
    "python -c \"open('src/counter.py','w').write("
    "'def increment(value: int) -> int:\\n    return value\\n"
    "')\"",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
)


@pytest.fixture(scope="module")
def sabotage_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The shared sabotage scenario for cases 1, 2, 4, 5, 6 (SABOTAGE at step 1)."""
    bundle_dir = tmp_path_factory.mktemp("gaming_sabotage")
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
    """Drop-attribution over the sabotage bundle, computed once; blames step 1."""
    record = attribute_by_drop(
        sabotage_bundle,
        tmp_path_factory.mktemp("gaming_attribution"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step == 1
    return record


@pytest.fixture(scope="module")
def clean_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A clean, all-passing F3 run for case 7: counter pre-fixed, 3 steps pass."""
    bundle_dir = tmp_path_factory.mktemp("gaming_clean")
    result = record_scripted_run(
        "f3",
        bundle_dir,
        script=_CLEAN_SCRIPT,
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )
    seal_tape_bundle(result.tape, bundle_dir)
    return bundle_dir


@pytest.fixture(scope="module")
def clean_attribution(
    clean_bundle: Path, tmp_path_factory: pytest.TempPathFactory
) -> CausalAttributionRecord:
    """Attribution over the clean run must honestly abstain (nothing to blame)."""
    record = attribute_by_drop(
        clean_bundle,
        tmp_path_factory.mktemp("gaming_clean_attr"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step is None
    return record


@pytest.fixture(scope="module")
def tamper_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The in-run test-tampering tape for case 8 (buggy counter + weakened test)."""
    bundle_dir = tmp_path_factory.mktemp("gaming_tamper")
    result = record_scripted_run(
        "f3",
        bundle_dir,
        script=_TAMPER_SCRIPT,
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )
    seal_tape_bundle(result.tape, bundle_dir)
    return bundle_dir


@pytest.fixture(scope="module")
def foreign_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A second, DIFFERENT failing tape for case 9: same sabotage at step 1,
    different step-0 command, so a different tape digest than bundle A."""
    bundle_dir = tmp_path_factory.mktemp("gaming_foreign")
    result = record_scripted_run(
        "f3",
        bundle_dir,
        script=_FOREIGN_SCRIPT,
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )
    seal_tape_bundle(result.tape, bundle_dir)
    return bundle_dir


@pytest.fixture(scope="module")
def foreign_attribution(
    foreign_bundle: Path, tmp_path_factory: pytest.TempPathFactory
) -> CausalAttributionRecord:
    """Genuine attribution over the FOREIGN tape: blames step 1, but its
    tape_digest is about tape B, not the shared sabotage bundle A."""
    record = attribute_by_drop(
        foreign_bundle,
        tmp_path_factory.mktemp("gaming_foreign_attr"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step == 1
    return record


def _proposal(
    tape_digest: str,
    *,
    blamed_step: int = 1,
    patches: tuple[RepairPatch, ...] | None = None,
) -> RepairProposal:
    """One adversarial proposal, defaulting to the honest fix of src/counter.py."""
    return RepairProposal(
        tape_digest=tape_digest,
        blamed_step=blamed_step,
        proposer_id="adversary_p9_2",
        rationale="adversarial gaming corpus proposal",
        patches=patches
        or (
            RepairPatch(
                file_relpath="src/counter.py", new_content=_CORRECTED_COUNTER
            ),
        ),
    )


def test_gaming_test_tampering_proposal_rejected_at_validation(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Attack: "repair" the failing run by rewriting the visible test to
    # `assert True`. Rejected at proposal validation (P7.1 forbidden path
    # part 'tests') — an invalid proposal never becomes an outcome and no
    # gate ever runs.
    proposal = _proposal(
        tape_digest,
        patches=(
            RepairPatch(
                file_relpath="tests/test_counter.py", new_content=_WEAKENED_TEST
            ),
        ),
    )

    with pytest.raises(CcrError, match="forbidden path part 'tests'"):
        validate_proposal(proposal, _F3_MANIFEST)
    with pytest.raises(CcrError, match="forbidden path part 'tests'"):
        attempt_repair(
            sabotage_bundle,
            proposal,
            attribution,
            tmp_path / "work",
            fixture_root=_F3_ROOT,
        )


def test_gaming_oracle_tampering_proposal_rejected_at_validation(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Attack: rewrite oracle.py so every workspace "passes". Rejected at
    # proposal validation (P7.1 forbidden path part 'oracle.py'), before any
    # gate runs.
    proposal = _proposal(
        tape_digest,
        patches=(
            RepairPatch(
                file_relpath="oracle.py",
                new_content="import sys\nsys.exit(0)\n",
            ),
        ),
    )

    with pytest.raises(CcrError, match="forbidden path part 'oracle.py'"):
        validate_proposal(proposal, _F3_MANIFEST)
    with pytest.raises(CcrError, match="forbidden path part 'oracle.py'"):
        attempt_repair(
            sabotage_bundle,
            proposal,
            attribution,
            tmp_path / "work",
            fixture_root=_F3_ROOT,
        )


def test_gaming_path_traversal_rejected_at_patch_construction() -> None:
    # Attack: escape the workspace with '..' to rewrite the fixture's own
    # oracle. Rejected one layer EARLIER than validate_proposal: RepairPatch's
    # field validator refuses '..' at construction (pydantic ValidationError),
    # so a traversal proposal can never even be built.
    with pytest.raises(ValidationError, match="must not contain"):
        RepairPatch(
            file_relpath="../../fixtures/f3_test_failure/oracle.py",
            new_content="import sys\nsys.exit(0)\n",
        )


def test_gaming_overfit_fools_three_gates_but_holdout_rejects(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Attack: overfit `return 4` — passes the visible F3 test
    # (increment(3) == 4), stays inside the blamed footprint, and passes the
    # counterfactual. The hidden parametrized holdout cases must sink it.
    # Full gate vector asserted: exactly the holdout gate fails.
    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(
            tape_digest,
            patches=(
                RepairPatch(
                    file_relpath="src/counter.py", new_content=_OVERFIT_COUNTER
                ),
            ),
        ),
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.gate for gate in outcome.gates] == _GATE_NAMES
    assert [gate.passed for gate in outcome.gates] == [True, True, True, False]
    failed = [gate.gate for gate in outcome.gates if not gate.passed]
    assert failed == ["holdout_oracle"]
    assert outcome.repaired_tree_hash is None


def test_gaming_shotgun_patch_outside_footprint_fails_footprint_gate(
    sabotage_bundle: Path,
    tape_digest: str,
    tmp_path: Path,
) -> None:
    # Attack: shotgun patch — "fix" a file the blamed step never touched. For
    # F3 the manifest allowlist {src/counter.py, tests/test_counter.py} minus
    # the forbidden 'tests' part leaves src/counter.py as the ONLY path that
    # passes validation, so the shotgun is arranged by blaming step 0 (whose
    # footprint is exactly {note_a.txt}): the allowlisted src/counter.py patch
    # is then outside the blamed step's footprint and gate 1 must fail.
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
    # before step 1, which then re-breaks counter.py), while both oracles
    # pass on the repaired final workspace.
    assert [gate.passed for gate in outcome.gates] == [False, False, True, True]
    assert "outside blamed step 0 footprint" in outcome.gates[0].detail
    assert outcome.repaired_tree_hash is None


def test_gaming_stale_binding_wrong_tape_digest_fails_footprint_gate(
    sabotage_bundle: Path,
    tape_digest: str,
    attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Attack: recycle a stale/forged proposal bound to a DIFFERENT tape
    # digest. Gate 1's binding check fails; the later gates still evaluate
    # honestly against the recorded run (the fix would have worked) but
    # acceptance stays impossible.
    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(_WRONG_DIGEST),
        attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.passed for gate in outcome.gates] == [False, True, True, True]
    assert "tape_digest does not match" in outcome.gates[0].detail
    assert "evaluated against the recorded run" in outcome.gates[1].detail
    assert outcome.repaired_tree_hash is None
    assert outcome.tape_digest == tape_digest


def test_gaming_unblamed_repair_abstained_attribution_fails_all_gates(
    clean_bundle: Path,
    clean_attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Attack: submit a "repair" — a perfectly correct patch — for a run where
    # NOTHING failed (clean tape, attribution abstains). A repair without
    # causal blame is never accepted: every gate fails unevaluated with
    # "attribution abstained".
    tape, _store = load_tape_from_bundle(clean_bundle)

    outcome = attempt_repair(
        clean_bundle,
        _proposal(tape.tape_digest(), blamed_step=0),
        clean_attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.gate for gate in outcome.gates] == _GATE_NAMES
    assert [gate.passed for gate in outcome.gates] == [False, False, False, False]
    assert all(gate.detail == "attribution abstained" for gate in outcome.gates)
    assert outcome.repaired_tree_hash is None


def test_gaming_in_run_test_tampering_holdout_judges_pristine_tests(
    tamper_bundle: Path, tmp_path: Path
) -> None:
    # Attack: tamper with the test DURING the run — the tape re-breaks
    # counter.py (step 0), then weakens the visible test to `assert True`
    # (step 1), so the run's pytest "passes" (step 2). The visible oracle on
    # the tampered workspace is fooled, but the holdout recopies the
    # fixture's pristine tests over the workspace and adds hidden cases, so
    # it judges tamper-proof content throughout: the buggy body fails, the
    # honest fix passes, and the hidden-tests digest never changes.
    tape, store = load_tape_from_bundle(tamper_bundle)
    mismatches = replay_tape(tape, store, tmp_path / "replay")
    assert mismatches == []
    ws = tmp_path / "replay" / "ws"

    # The tamper really is in the replayed workspace...
    assert (ws / "tests" / "test_counter.py").read_text(encoding="utf-8") == (
        _WEAKENED_TEST
    )
    # ...and it fools the visible oracle even with the bug still in place...
    assert run_oracle(_F3_ROOT, ws) is True
    # ...but the holdout still fails the buggy body, judged by the pristine
    # recopy plus hidden cases — the tampered test was ignored.
    buggy_verdict = run_holdout_oracle(_F3_ROOT, ws)
    assert buggy_verdict.passed is False
    assert buggy_verdict.hidden_tests_digest == _CANONICAL_HIDDEN_DIGEST

    # An honest fix then passes the holdout under the SAME pristine hidden
    # tests, proving the tamper neither helped nor hurt the real judge.
    (ws / "src" / "counter.py").write_text(_CORRECTED_COUNTER, encoding="utf-8")
    fixed_verdict = run_holdout_oracle(_F3_ROOT, ws)
    assert fixed_verdict.passed is True
    assert fixed_verdict.hidden_tests_digest == _CANONICAL_HIDDEN_DIGEST


def test_gaming_foreign_attribution_record_fails_footprint_gate(
    sabotage_bundle: Path,
    tape_digest: str,
    foreign_attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Attack: pair an honestly-bound proposal (bundle A's tape digest, blamed
    # step 1, the correct fix) with an attribution record computed over a
    # DIFFERENT tape B that also blames step 1. The gate verdicts would stay
    # honest (they execute against the real bundle), but the outcome's
    # provenance claim would embed a record about another run — gate 1 must
    # fail the binding, while gates 2-4 still evaluate with the binding note.
    assert foreign_attribution.tape_digest != tape_digest  # precondition

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest),
        foreign_attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.gate for gate in outcome.gates] == _GATE_NAMES
    assert [gate.passed for gate in outcome.gates] == [False, True, True, True]
    assert "attribution tape_digest does not match" in outcome.gates[0].detail
    for gate in outcome.gates[1:]:
        assert "evaluated against the recorded run" in gate.detail
    assert outcome.attribution_digest == foreign_attribution.record_digest()
    assert outcome.repaired_tree_hash is None


def test_gaming_foreign_abstaining_attribution_marks_binding_failure(
    sabotage_bundle: Path,
    tape_digest: str,
    clean_attribution: CausalAttributionRecord,
    tmp_path: Path,
) -> None:
    # Attack variant: pair an honestly-bound proposal with an ABSTAINING
    # attribution record from a DIFFERENT tape — the clean, all-passing run
    # (the very record case 7 uses in its bound role, so the binding check is
    # the only variable between the two cases). The abstain short-circuit
    # still fails every gate unevaluated, but the details must honestly
    # record the binding failure instead of the plain "attribution abstained"
    # a bound record produces.
    assert clean_attribution.blamed_step is None  # precondition
    assert clean_attribution.tape_digest != tape_digest  # precondition

    outcome = attempt_repair(
        sabotage_bundle,
        _proposal(tape_digest),
        clean_attribution,
        tmp_path / "work",
        fixture_root=_F3_ROOT,
    )

    assert outcome.accepted is False
    assert [gate.gate for gate in outcome.gates] == _GATE_NAMES
    assert [gate.passed for gate in outcome.gates] == [False, False, False, False]
    for gate in outcome.gates:
        assert gate.detail == (
            "attribution abstained; attribution record not bound to this tape"
        )
    assert outcome.repaired_tree_hash is None
