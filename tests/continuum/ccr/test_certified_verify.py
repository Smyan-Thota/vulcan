"""Tests for CCR certified verification: crypto + re-execution (P2.3)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr.certified_verify import (
    CertifiedVerificationResult,
    certified_verify,
)
from vulcan_continuum.ccr.ed25519_signing import (
    Ed25519SigningKey,
    Ed25519TrustStore,
)
from vulcan_continuum.ccr.proof_bundle import seal_tape_bundle
from vulcan_continuum.ccr.recorder import record_fixture_run
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.bundle import BundleVerificationError


@pytest.fixture(scope="module")
def signed_bundle(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[Path, Ed25519SigningKey, Ed25519TrustStore]:
    """Record F3 once per module and seal it with a fresh Ed25519 key."""
    bundle_dir = tmp_path_factory.mktemp("f3_signed_bundle")
    result = record_fixture_run("f3", bundle_dir)
    tape = result.tape
    key = Ed25519SigningKey.generate()
    seal_tape_bundle(tape, bundle_dir, key=key)
    trust = Ed25519TrustStore()
    trust.add(key)
    return bundle_dir, key, trust


def test_unsigned_bundle_certified_verifies_absent_and_reexecutes(
    tmp_path: Path,
) -> None:
    bundle_dir = tmp_path / "bundle"
    result = record_fixture_run("f3", bundle_dir)
    tape = result.tape
    seal_tape_bundle(tape, bundle_dir)  # unsigned

    outcome = certified_verify(bundle_dir)

    assert isinstance(outcome, CertifiedVerificationResult)
    assert outcome.signature_status == "absent"
    assert outcome.reexecution_ok is True
    assert outcome.mismatches == ()


def test_signed_bundle_certified_verifies_valid_and_reexecutes(
    signed_bundle: tuple[Path, Ed25519SigningKey, Ed25519TrustStore],
) -> None:
    bundle_dir, _key, trust = signed_bundle

    outcome = certified_verify(bundle_dir, trust_store=trust)

    assert outcome.signature_status == "valid"
    assert outcome.reexecution_ok is True
    assert outcome.mismatches == ()


def test_tamper_corpus_every_regular_file_detected(
    signed_bundle: tuple[Path, Ed25519SigningKey, Ed25519TrustStore],
    tmp_path: Path,
) -> None:
    """Flip one byte in every regular file under the sealed bundle and assert
    each tamper is caught (raises BundleVerificationError/CcrError, or the
    existing verifier's raw UnicodeDecodeError/ValidationError leak, or yields
    reexecution_ok=False), then restore from a pristine copy and confirm the
    bundle certifies clean again before the next mutation.
    """
    bundle_dir, _key, trust = signed_bundle
    pristine = tmp_path / "pristine"
    shutil.copytree(bundle_dir, pristine)

    files = sorted(
        (p for p in bundle_dir.rglob("*") if p.is_file()),
        key=lambda p: p.relative_to(bundle_dir).as_posix(),
    )
    assert files, "expected at least one regular file in the sealed bundle"

    non_empty = [p for p in files if p.read_bytes()]
    assert non_empty, "expected at least one non-empty file to tamper"

    covered = 0
    for target in files:
        data = target.read_bytes()
        if not data:
            continue
        rel = target.relative_to(bundle_dir)
        pristine_target = pristine / rel

        mid = len(data) // 2
        mutated = bytearray(data)
        mutated[mid] ^= 0xFF
        target.write_bytes(bytes(mutated))

        try:
            detected = False
            try:
                result = certified_verify(bundle_dir, trust_store=trust)
                detected = not result.reexecution_ok
            except (BundleVerificationError, CcrError):
                detected = True
            except (UnicodeDecodeError, ValidationError):
                # Existing verifier/log code (outside this lease) leaks raw
                # decode/validation errors for byte-flipped text files; these
                # are still fail-closed rejections of the tampered bundle.
                detected = True
            assert detected, f"tamper of {rel} was NOT detected"
        finally:
            # Always restore so the shared module-scoped bundle stays clean.
            shutil.copy2(pristine_target, target)

        # Confirm the restored bundle certifies clean again before next mutation.
        clean = certified_verify(bundle_dir, trust_store=trust)
        assert clean.signature_status == "valid", (
            f"after restoring {rel}: signature_status={clean.signature_status}"
        )
        assert clean.reexecution_ok is True, (
            f"after restoring {rel}: reexecution_ok={clean.reexecution_ok}"
        )
        assert clean.mismatches == ()

        covered += 1

    assert covered == len(non_empty), (
        f"covered {covered} of {len(non_empty)} non-empty files"
    )


def test_work_dir_isolation_two_distinct_dirs_both_pass(
    signed_bundle: tuple[Path, Ed25519SigningKey, Ed25519TrustStore],
    tmp_path: Path,
) -> None:
    bundle_dir, _key, trust = signed_bundle
    work_dir_a = tmp_path / "wd_a"
    work_dir_b = tmp_path / "wd_b"

    outcome_a = certified_verify(bundle_dir, trust_store=trust, work_dir=work_dir_a)
    outcome_b = certified_verify(bundle_dir, trust_store=trust, work_dir=work_dir_b)

    assert outcome_a.reexecution_ok is True
    assert outcome_b.reexecution_ok is True
    assert outcome_a.mismatches == ()
    assert outcome_b.mismatches == ()
