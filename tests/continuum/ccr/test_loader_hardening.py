"""Loader hardening: corrupt (non-UTF-8) bundle files must fail closed (P2.3 fix).

When a sealed bundle's ``manifest.json`` or ``evidence.jsonl`` is tampered so the
file is no longer valid UTF-8 (XOR 0xFF on an ASCII byte yields a high byte), the
loaders must raise their documented fail-closed error types instead of leaking a
raw ``UnicodeDecodeError``. ``UnicodeDecodeError`` and ``json.JSONDecodeError``
are both ``ValueError`` subclasses; this packet makes the exception contract
consistent: any unreadable/corrupt file content raises the module's documented
error type.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.ccr.certified_verify import certified_verify
from vulcan_continuum.ccr.proof_bundle import seal_tape_bundle
from vulcan_continuum.ccr.recorder import record_fixture_run
from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.log import EvidenceLog, EvidenceLogError


def _build_sealed_bundle(bundle_dir: Path) -> None:
    """Record F3 and seal it (unsigned) into *bundle_dir*."""
    result = record_fixture_run("f3", bundle_dir)
    tape = result.tape
    seal_tape_bundle(tape, bundle_dir)


def _flip_middle_byte(path: Path) -> None:
    """XOR 0xFF on the middle byte of *path* (deterministic single-byte tamper)."""
    data = bytearray(path.read_bytes())
    assert data, f"cannot tamper empty file: {path}"
    mid = len(data) // 2
    data[mid] ^= 0xFF
    path.write_bytes(bytes(data))


def test_tampered_manifest_raises_bundle_verification_error_not_decode_error(
    tmp_path: Path,
) -> None:
    bundle_dir = tmp_path / "bundle"
    _build_sealed_bundle(bundle_dir)

    manifest_path = bundle_dir / "manifest.json"
    _flip_middle_byte(manifest_path)

    with pytest.raises(BundleVerificationError) as exc_info:
        BundleManifest.load(bundle_dir)

    # The documented error type must escape, not the raw UnicodeDecodeError.
    assert not isinstance(exc_info.value, UnicodeDecodeError)
    # The original decode failure is chained as the cause.
    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)


def test_tampered_evidence_log_raises_evidence_log_error(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    _build_sealed_bundle(bundle_dir)

    log_path = bundle_dir / "evidence.jsonl"
    _flip_middle_byte(log_path)

    with pytest.raises(EvidenceLogError) as exc_info:
        EvidenceLog(log_path)

    assert not isinstance(exc_info.value, UnicodeDecodeError)
    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)


def test_tampered_evidence_log_rejected_by_disconnected_verifier(
    tmp_path: Path,
) -> None:
    bundle_dir = tmp_path / "bundle"
    _build_sealed_bundle(bundle_dir)

    log_path = bundle_dir / "evidence.jsonl"
    _flip_middle_byte(log_path)

    # The disconnected verifier wraps EvidenceLogError into BundleVerificationError.
    with pytest.raises(BundleVerificationError) as exc_info:
        DisconnectedVerifier().verify(bundle_dir)

    assert isinstance(exc_info.value.__cause__, EvidenceLogError)


def test_certified_verify_rejects_tampered_manifest(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    _build_sealed_bundle(bundle_dir)

    manifest_path = bundle_dir / "manifest.json"
    _flip_middle_byte(manifest_path)

    with pytest.raises(BundleVerificationError):
        certified_verify(bundle_dir)


def test_untampered_bundle_loads_and_verifies_clean(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    _build_sealed_bundle(bundle_dir)

    manifest = BundleManifest.load(bundle_dir)
    assert manifest.manifest_digest is not None

    log = EvidenceLog(bundle_dir / "evidence.jsonl")
    log.verify_chain()
    assert len(log.records) > 0

    verification = DisconnectedVerifier().verify(bundle_dir)
    assert verification.signature_status.value == "absent"

    outcome = certified_verify(bundle_dir)
    assert outcome.reexecution_ok is True
    assert outcome.mismatches == ()
