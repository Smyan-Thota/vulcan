"""Tests for CCR trace extraction + property oracle (P4.2).

Turns a sealed tape bundle into a proposition trace and checks the formal
CCR properties against it using the P4.1 LTLf evaluator.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vulcan_continuum.ccr.proof_bundle import (
    load_tape_from_bundle,
    seal_tape_bundle,
)
from vulcan_continuum.ccr.properties import (
    CCR_PROPERTIES,
    OracleVerdict,
    PropertyVerdict,
    check_bundle,
    check_tape,
    extract_trace,
)
from vulcan_continuum.ccr.recorder import record_fixture_run
from vulcan_continuum.ccr.tape import TapeStep, WorldTape
from vulcan_continuum.evidence.bundle import BundleVerificationError

FIXTURES_ROOT = Path(__file__).resolve().parents[3] / "fixtures"
F3_MANIFEST_PATH = FIXTURES_ROOT / "f3_test_failure" / "manifest.json"

_HEX = "0123456789abcdef"
H0 = "a" * 64
H1 = "b" * 64


def _step(
    sequence_no: int,
    command: str,
    *,
    exit_code: int = 0,
    pre: str = H0,
    post: str = H0,
    stdout: str = "c" * 64,
    stderr: str = "d" * 64,
) -> TapeStep:
    return TapeStep(
        sequence_no=sequence_no,
        kind="command",
        command=command,
        cwd_relpath=".",
        exit_code=exit_code,
        stdout_digest=stdout,
        stderr_digest=stderr,
        pre_tree_hash=pre,
        post_tree_hash=post,
    )


def _tape(steps: tuple[TapeStep, ...], *, fixture_id: str = "f3_test_failure_v1") -> WorldTape:
    initial = steps[0].pre_tree_hash if steps else H0
    final = steps[-1].post_tree_hash if steps else H0
    return WorldTape(
        fixture_id=fixture_id,
        seed=3,
        initial_snapshot_digest=H0,
        initial_tree_hash=initial,
        final_tree_hash=final,
        steps=steps,
    )


def _manifest(allowed_commands: list[str], repair_budget: int = 1) -> dict[str, object]:
    return {
        "fixture_id": "f3_test_failure_v1",
        "allowed_commands": allowed_commands,
        "repair_budget": repair_budget,
    }


# --------------------------------------------------------------------------- #
# 1. Real F3 bundle, real manifest.
# --------------------------------------------------------------------------- #


def test_real_f3_bundle_all_properties_hold(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    result = record_fixture_run("f3", bundle_dir)
    tape = result.tape
    seal_tape_bundle(tape, bundle_dir)

    verdict = check_bundle(bundle_dir, F3_MANIFEST_PATH)

    assert verdict.tape_digest == tape.tape_digest()
    by_name = {v.property_name: v.holds for v in verdict.verdicts}
    # The injected command is "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
    # which is present in the real manifest's allowed_commands.
    assert by_name["no_disallowed_commands"] is True
    assert by_name["no_budget_exceeded"] is True
    # Single step: Next is vacuously false, so halt_after_failure holds.
    assert by_name["halt_after_failure"] is True


# --------------------------------------------------------------------------- #
# 2. Disallowed command fails the property.
# --------------------------------------------------------------------------- #


def test_disallowed_command_fails_no_disallowed_commands() -> None:
    steps = (
        _step(0, "rm -rf /tmp/x", exit_code=0),
        _step(1, "python oracle.py", exit_code=0),
    )
    tape = _tape(steps)
    manifest = _manifest(allowed_commands=["python oracle.py"])

    verdict = check_tape(tape, manifest)
    by_name = {v.property_name: v.holds for v in verdict.verdicts}
    assert by_name["no_disallowed_commands"] is False


# --------------------------------------------------------------------------- #
# 3. Failing step followed by a mutating step fails halt_after_failure.
# --------------------------------------------------------------------------- #


def test_halt_after_failure_fails_when_failure_then_mutation() -> None:
    steps = (
        _step(0, "python oracle.py", exit_code=1, pre=H0, post=H0),
        _step(1, "python oracle.py", exit_code=0, pre=H0, post=H1),
    )
    tape = _tape(steps)
    manifest = _manifest(allowed_commands=["python oracle.py"])

    verdict = check_tape(tape, manifest)
    by_name = {v.property_name: v.holds for v in verdict.verdicts}
    assert by_name["halt_after_failure"] is False


# --------------------------------------------------------------------------- #
# 4. Three repeated failing runs with repair_budget=1 -> budget exceeded at
#    the third step, no_budget_exceeded fails.
# --------------------------------------------------------------------------- #


def test_budget_exceeded_at_third_repeated_failure() -> None:
    cmd = "python oracle.py"
    steps = (
        _step(0, cmd, exit_code=1),
        _step(1, cmd, exit_code=1),
        _step(2, cmd, exit_code=1),
    )
    tape = _tape(steps)
    manifest = _manifest(allowed_commands=[cmd], repair_budget=1)

    trace = extract_trace(tape, manifest)
    # repeat_failing_command is false at step 0, true at 1 and 2.
    assert "repeat_failing_command" not in trace[0]
    assert "repeat_failing_command" in trace[1]
    assert "repeat_failing_command" in trace[2]
    # budget_exceeded only at step 2 (count 2 > budget 1).
    assert "budget_exceeded" not in trace[0]
    assert "budget_exceeded" not in trace[1]
    assert "budget_exceeded" in trace[2]

    verdict = check_tape(tape, manifest)
    by_name = {v.property_name: v.holds for v in verdict.verdicts}
    assert by_name["no_budget_exceeded"] is False


# --------------------------------------------------------------------------- #
# 5. verdict_digest is deterministic across identical evaluations.
# --------------------------------------------------------------------------- #


def test_verdict_digest_deterministic() -> None:
    steps = (
        _step(0, "python oracle.py", exit_code=0),
        _step(1, "python oracle.py", exit_code=0),
    )
    tape = _tape(steps)
    manifest = _manifest(allowed_commands=["python oracle.py"])

    v1 = check_tape(tape, manifest)
    v2 = check_tape(tape, manifest)
    assert v1.verdict_digest() == v2.verdict_digest()
    # The digest is a 64-hex SHA-256.
    assert len(v1.verdict_digest()) == 64
    assert all(c in _HEX for c in v1.verdict_digest())


# --------------------------------------------------------------------------- #
# 6. Tampered evidence log -> check_bundle raises BundleVerificationError.
# --------------------------------------------------------------------------- #


def test_tampered_bundle_raises_on_check(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    result = record_fixture_run("f3", bundle_dir)
    tape = result.tape
    seal_tape_bundle(tape, bundle_dir)

    log_path = bundle_dir / "evidence.jsonl"
    data = bytearray(log_path.read_bytes())
    mid = len(data) // 2
    data[mid] ^= 0xFF
    log_path.write_bytes(bytes(data))

    with pytest.raises(BundleVerificationError):
        check_bundle(bundle_dir, F3_MANIFEST_PATH)


# --------------------------------------------------------------------------- #
# Sanity: CCR_PROPERTIES exposes the three documented properties.
# --------------------------------------------------------------------------- #


def test_ccr_properties_keys() -> None:
    assert set(CCR_PROPERTIES) == {
        "no_disallowed_commands",
        "no_budget_exceeded",
        "halt_after_failure",
    }


# --------------------------------------------------------------------------- #
# Sanity: PropertyVerdict / OracleVerdict are frozen.
# --------------------------------------------------------------------------- #


def test_models_are_frozen() -> None:
    pv = PropertyVerdict(property_name="x", holds=True)
    ov = OracleVerdict(tape_digest=H0, verdicts=(pv,))
    with pytest.raises(Exception):
        pv.holds = False  # type: ignore[misc]
    with pytest.raises(Exception):
        ov.tape_digest = H1  # type: ignore[misc]
