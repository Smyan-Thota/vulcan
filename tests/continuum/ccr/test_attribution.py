"""Tests for CCR causal attribution by drop-interventions (P3.3).

Blinded blame: given only a sealed (possibly corrupted) multi-step tape, find the
recorded step that caused failure by dropping each step in order and watching
which drop flips the oracle from failing to passing. The first flip-to-pass
wins; if no single-step drop flips the outcome, the record honestly abstains
(``blamed_step is None``).
"""

from __future__ import annotations

from pathlib import Path

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.fork_engine import CounterfactualOutcome
from vulcan_continuum.ccr.proof_bundle import seal_tape_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT, record_scripted_run

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"

# Pre-patch that fixes the F3 off-by-one bug before the initial snapshot.
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"

# Three-step scripted F3 run whose STEP 1 is the saboteur: step 0 writes a benign
# note, step 1 re-breaks counter.py, step 2 runs pytest (which then fails).
_SABOTEUR_SCRIPT = [
    "python -c \"open('note_a.txt','w').write('a')\"",
    "python -c \"open('src/counter.py','w').write('def increment(value: int) -> int:\\n    return value\\n')\"",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
]


def _record_and_seal_scripted(
    bundle_dir: Path, script: list[str]
) -> Path:
    result = record_scripted_run(
        "f3",
        bundle_dir,
        script=script,
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )
    seal_tape_bundle(result.tape, bundle_dir)
    return bundle_dir


def test_drop_intervention_blames_saboteur_step(tmp_path: Path) -> None:
    bundle = _record_and_seal_scripted(tmp_path / "bundle", _SABOTEUR_SCRIPT)

    record = attribute_by_drop(
        bundle, tmp_path / "work", fixture_root=_F3_ROOT
    )

    assert isinstance(record, CausalAttributionRecord)
    assert record.blamed_step == 1
    assert len(record.outcomes) == 3
    assert all(isinstance(o, CounterfactualOutcome) for o in record.outcomes)
    # Dropping the benign note step (k=0) does not flip the oracle: counter.py
    # is still re-broken by step 1, so pytest still fails.
    assert record.outcomes[0].outcome_flipped is False
    assert record.outcomes[0].counterfactual_oracle_passed is False


def test_all_passing_tape_abstains(tmp_path: Path) -> None:
    # Same pre-patch fix, but no saboteur step: just the benign note and pytest,
    # which now passes. Baseline oracle passes, so attribution abstains.
    passing_script = [
        "python -c \"open('note_a.txt','w').write('a')\"",
        "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
    ]
    bundle = _record_and_seal_scripted(tmp_path / "bundle", passing_script)

    record = attribute_by_drop(
        bundle, tmp_path / "work", fixture_root=_F3_ROOT
    )

    assert record.blamed_step is None
    assert record.outcomes == ()


def test_record_digest_is_deterministic() -> None:
    record_a = CausalAttributionRecord(
        tape_digest="0" * 64, blamed_step=None, outcomes=()
    )
    record_b = CausalAttributionRecord(
        tape_digest="0" * 64, blamed_step=None, outcomes=()
    )

    assert record_a.record_digest() == record_b.record_digest()
    assert isinstance(record_a.record_digest(), str)
    assert len(record_a.record_digest()) == 64
