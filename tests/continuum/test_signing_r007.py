"""R-007: identity metadata must be bound into the HMAC signing payload."""

from __future__ import annotations

from vulcan_continuum.evidence.signing import (
    BundleSignature,
    LocalTestSigningKey,
    SignatureAlgorithm,
    SignatureTrustStore,
)


def test_spoofed_identity_id_fails_verification() -> None:
    digest = "a" * 64
    key = LocalTestSigningKey.generate(identity_id="legitimate-signer")
    signature = key.sign_digest(digest)

    spoofed = signature.model_copy(update={"identity_id": "attacker-signer"})
    assert not key.verify_digest(
        digest,
        spoofed.signature_hex,
        identity_id=spoofed.identity_id,
        key_id=spoofed.key_id,
    )


def test_spoofed_key_id_fails_verification() -> None:
    digest = "b" * 64
    key = LocalTestSigningKey.generate(identity_id="signer")
    signature = key.sign_digest(digest)

    assert not key.verify_digest(
        digest,
        signature.signature_hex,
        identity_id=signature.identity_id,
        key_id="forged-key-id",
    )


def test_bound_identity_round_trip_verifies() -> None:
    digest = "c" * 64
    key = LocalTestSigningKey.generate(identity_id="worker-1")
    signature = key.sign_digest(digest)
    assert key.verify_digest(
        digest,
        signature.signature_hex,
        identity_id=signature.identity_id,
        key_id=signature.key_id,
    )


def test_delimiter_ambiguous_identity_cannot_spoof_via_trust_store() -> None:
    """Colon-splitting ambiguity must not rebind identity under the same secret."""
    digest = "d" * 64
    secret = b"z" * 32
    signer = LocalTestSigningKey(
        identity_id="alice:bob",
        key_id="carol",
        secret=secret,
    )
    signature = signer.sign_digest(digest)
    store = SignatureTrustStore({signer.key_id: secret, "bob:carol": secret})
    spoofed = BundleSignature(
        algorithm=SignatureAlgorithm.HMAC_SHA256,
        identity_id="alice",
        key_id="bob:carol",
        signature_hex=signature.signature_hex,
    )
    assert store.verify(digest, signature)
    assert not store.verify(digest, spoofed)
