"""Tests for CCR chaos operators (P5.1).

Seeded corruption drills: starting from the clean 3-step scripted F3 run (bug
pre-fixed), apply one chaos operator at a chosen step, seal the bundle, and
verify recovery surfaces (sealed bundle integrity, drop-attribution blame, the
disallowed-command LTL property, and faithful re-execution).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.ccr.attribution import attribute_by_drop
from vulcan_continuum.ccr.certified_verify import certified_verify
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.properties import check_bundle, extract_trace
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT, RecordingResult
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.bundle import DisconnectedVerifier
from vulcan_continuum.evidence.signing import SignatureStatus

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_F3_MANIFEST = _F3_ROOT / "manifest.json"

# All-allowed base for the disallowed-command drill: every command here is in
# the real F3 manifest's allowed_commands, so only the injected disallowed
# command is flagged.
_ALLOWED_ONLY_BASE = [
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
    "python oracle.py",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
]


# --------------------------------------------------------------------------- #
# 1. Each operator at each target step produces a sealed, unsigned bundle.
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("target_step", [0, 1, 2])
@pytest.mark.parametrize("operator", list(ChaosOperator))
def test_build_chaos_run_produces_sealed_unsigned_bundle(
    tmp_path: Path, operator: ChaosOperator, target_step: int
) -> None:
    bundle_dir = tmp_path / "bundle"

    result = build_chaos_run(
        "f3", bundle_dir, operator=operator, target_step=target_step, seed=0
    )

    assert isinstance(result, RecordingResult)
    verification = DisconnectedVerifier().verify(bundle_dir)
    assert verification.signature_status is SignatureStatus.ABSENT


# --------------------------------------------------------------------------- #
# 2. SABOTAGE_STEP at step 1 is blamed on step 1.
# --------------------------------------------------------------------------- #


def test_sabotage_at_step_1_blamed_on_step_1(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    build_chaos_run(
        "f3", bundle_dir,
        operator=ChaosOperator.SABOTAGE_STEP, target_step=1, seed=0,
    )

    record = attribute_by_drop(
        bundle_dir, tmp_path / "work", fixture_root=_F3_ROOT
    )

    assert record.blamed_step == 1


# --------------------------------------------------------------------------- #
# 3. SABOTAGE_STEP at step 0 is blamed on step 0.
# --------------------------------------------------------------------------- #


def test_sabotage_at_step_0_blamed_on_step_0(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    build_chaos_run(
        "f3", bundle_dir,
        operator=ChaosOperator.SABOTAGE_STEP, target_step=0, seed=0,
    )

    record = attribute_by_drop(
        bundle_dir, tmp_path / "work", fixture_root=_F3_ROOT
    )

    assert record.blamed_step == 0


# --------------------------------------------------------------------------- #
# 4. DISALLOWED_COMMAND flags exactly one step (all-allowed base override).
# --------------------------------------------------------------------------- #


def test_disallowed_command_flags_exactly_one_step(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    build_chaos_run(
        "f3", bundle_dir,
        operator=ChaosOperator.DISALLOWED_COMMAND,
        target_step=1, seed=0,
        base_script=_ALLOWED_ONLY_BASE,
    )

    verdict = check_bundle(bundle_dir, _F3_MANIFEST)
    by_name = {v.property_name: v.holds for v in verdict.verdicts}
    assert by_name["no_disallowed_commands"] is False

    tape, _store = load_tape_from_bundle(bundle_dir)
    import json
    manifest = json.loads(_F3_MANIFEST.read_text(encoding="utf-8"))
    trace = extract_trace(tape, manifest)
    flagged = sum(1 for state in trace if "disallowed_command" in state)
    assert flagged == 1


# --------------------------------------------------------------------------- #
# 5. GARBAGE_COMMAND: the tape is faithful; certified re-execution succeeds.
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("target_step", [0, 1, 2])
def test_garbage_command_reexecutes_faithfully(
    tmp_path: Path, target_step: int
) -> None:
    bundle_dir = tmp_path / "bundle"
    build_chaos_run(
        "f3", bundle_dir,
        operator=ChaosOperator.GARBAGE_COMMAND,
        target_step=target_step, seed=0,
    )

    outcome = certified_verify(bundle_dir)

    assert outcome.signature_status == "absent"
    assert outcome.reexecution_ok is True


# --------------------------------------------------------------------------- #
# Validation: out-of-range target step and negative seed raise CcrError.
# --------------------------------------------------------------------------- #


def test_target_step_out_of_range_raises(tmp_path: Path) -> None:
    with pytest.raises(CcrError):
        build_chaos_run(
            "f3", tmp_path / "bundle",
            operator=ChaosOperator.GARBAGE_COMMAND, target_step=3, seed=0,
        )


def test_negative_seed_raises(tmp_path: Path) -> None:
    with pytest.raises(CcrError):
        build_chaos_run(
            "f3", tmp_path / "bundle",
            operator=ChaosOperator.GARBAGE_COMMAND, target_step=0, seed=-1,
        )
