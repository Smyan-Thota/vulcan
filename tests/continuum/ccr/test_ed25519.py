"""Tests for real Ed25519 asymmetric bundle signing (P2.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.ccr.ed25519_signing import (
    Ed25519SigningKey,
    Ed25519TrustStore,
)
from vulcan_continuum.ccr.proof_bundle import (
    load_tape_from_bundle,
    seal_tape_bundle,
)
from vulcan_continuum.ccr.recorder import record_fixture_run
from vulcan_continuum.evidence.bundle import (
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.signing import (
    LocalTestSigningKey,
    SignatureAlgorithm,
    SignatureStatus,
)


def _record_and_seal(
    tmp_path: Path,
) -> tuple[object, Path, Ed25519SigningKey, Ed25519TrustStore]:
    result = record_fixture_run("f3", tmp_path / "bundle")
    tape = result.tape  # type: ignore[attr-defined]
    bundle_dir = tmp_path / "bundle"

    key = Ed25519SigningKey.generate()
    seal_tape_bundle(tape, bundle_dir, key=key)

    ed_store = Ed25519TrustStore()
    ed_store.add(key)
    return tape, bundle_dir, key, ed_store


def test_ed25519_signed_bundle_verifies_valid(tmp_path: Path) -> None:
    _tape, bundle_dir, _key, ed_store = _record_and_seal(tmp_path)

    result = DisconnectedVerifier().verify(bundle_dir, trust_store=ed_store)
    assert result.signature_status == SignatureStatus.VALID


def test_ed25519_signed_bundle_load_round_trips_tape(tmp_path: Path) -> None:
    tape, bundle_dir, _key, ed_store = _record_and_seal(tmp_path)

    loaded_tape, store = load_tape_from_bundle(bundle_dir, trust_store=ed_store)
    assert loaded_tape.tape_digest() == tape.tape_digest()  # type: ignore[attr-defined]
    assert loaded_tape == tape
    assert store.root == (bundle_dir / "artifacts")


def test_ed25519_signed_bundle_without_trust_store_fails_closed(
    tmp_path: Path,
) -> None:
    _tape, bundle_dir, _key, _ed_store = _record_and_seal(tmp_path)

    with pytest.raises(BundleVerificationError):
        DisconnectedVerifier().verify(bundle_dir)


def test_ed25519_wrong_public_key_fails_closed(tmp_path: Path) -> None:
    _tape, bundle_dir, _key, _ed_store = _record_and_seal(tmp_path)

    wrong_store = Ed25519TrustStore()
    wrong_store.add(Ed25519SigningKey.generate())

    with pytest.raises(BundleVerificationError, match="signature verification failed"):
        DisconnectedVerifier().verify(bundle_dir, trust_store=wrong_store)


def test_ed25519_load_without_trust_store_fails_closed(tmp_path: Path) -> None:
    _tape, bundle_dir, _key, _ed_store = _record_and_seal(tmp_path)

    with pytest.raises(BundleVerificationError):
        load_tape_from_bundle(bundle_dir)


def test_ed25519_load_with_wrong_trust_store_fails_closed(tmp_path: Path) -> None:
    _tape, bundle_dir, _key, _ed_store = _record_and_seal(tmp_path)

    wrong_store = Ed25519TrustStore()
    wrong_store.add(Ed25519SigningKey.generate())

    with pytest.raises(BundleVerificationError):
        load_tape_from_bundle(bundle_dir, trust_store=wrong_store)


def test_ed25519_trust_store_rejects_hmac_signature() -> None:
    key = Ed25519SigningKey.generate()
    store = Ed25519TrustStore()
    store.add(key)

    hmac_key = LocalTestSigningKey.generate()
    digest = "0" * 64
    hmac_signature = hmac_key.sign_digest(digest)
    assert hmac_signature.algorithm == SignatureAlgorithm.HMAC_SHA256

    assert store.verify(digest, hmac_signature) is False


def test_ed25519_trust_store_rejects_signature_over_different_digest(
    tmp_path: Path,
) -> None:
    _tape, bundle_dir, key, ed_store = _record_and_seal(tmp_path)

    manifest = DisconnectedVerifier().verify(bundle_dir, trust_store=ed_store)
    assert manifest.signature_status == SignatureStatus.VALID

    from vulcan_continuum.evidence.bundle import BundleManifest

    sealed = BundleManifest.load(bundle_dir)
    assert sealed.signature is not None
    different_digest = "1" * 64
    assert different_digest != sealed.manifest_digest

    assert ed_store.verify(different_digest, sealed.signature) is False


def test_ed25519_signing_key_key_id_derived_from_public_bytes() -> None:
    import hashlib

    key = Ed25519SigningKey.generate()
    expected = hashlib.sha256(bytes.fromhex(key.public_key_hex())).hexdigest()[:16]
    assert key.key_id == expected
    assert len(key.public_key_hex()) == 64  # 32 raw bytes -> 64 hex chars


def test_ed25519_signature_is_128_hex_chars() -> None:
    key = Ed25519SigningKey.generate()
    digest = "a" * 64
    signature = key.sign_digest(digest)
    assert signature.algorithm == SignatureAlgorithm.ED25519
    assert len(signature.signature_hex) == 128
    assert signature.certificate_status == "local_ed25519_no_cert"


def test_ed25519_sign_digest_rejects_non_hex_digest() -> None:
    key = Ed25519SigningKey.generate()
    with pytest.raises(ValueError):
        key.sign_digest("not-hex")
