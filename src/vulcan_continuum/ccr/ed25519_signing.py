"""Real Ed25519 asymmetric signing for CCR proof bundles (P2.2).

Replaces the test-only HMAC bundle signatures with real Ed25519 detached
signatures over the sealed ``manifest_digest``. Anyone holding only the public
key can verify; the private key is never serialized to disk by this module.

Context: src/vulcan_continuum/ccr/ed25519_signing.py — CCR Ed25519 signing.

The signing key and trust store duck-type the surface
:meth:`vulcan_continuum.evidence.bundle.BundleManifest.sign` and
:class:`vulcan_continuum.evidence.signing.SignatureTrustStore` use, so they
slot into ``seal_tape_bundle`` / ``DisconnectedVerifier`` without touching
those modules.
"""

from __future__ import annotations

import hashlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)

from vulcan_continuum.evidence.signing import (
    BundleSignature,
    SignatureAlgorithm,
)

_HEX_DIGITS = frozenset("0123456789abcdef")


def _normalize_manifest_digest(value: str) -> str:
    lowered = value.lower()
    if len(lowered) != 64 or any(c not in _HEX_DIGITS for c in lowered):
        raise ValueError("manifest_digest must be 64-char lowercase hex SHA-256")
    return lowered


class Ed25519SigningKey:
    """Ed25519 private signing key for CCR bundle signatures.

    Duck-types the ``identity_id`` / ``key_id`` / ``sign_digest`` surface that
    :meth:`BundleManifest.sign` calls, so it can be passed straight into
    ``seal_tape_bundle(..., key=...)``. The private key is held in memory only;
    this module exposes no save/serialize path for it.
    """

    def __init__(
        self,
        *,
        identity_id: str,
        private_key: Ed25519PrivateKey,
        public_key: Ed25519PublicKey,
        key_id: str,
    ) -> None:
        if not identity_id or not identity_id.strip():
            raise ValueError("identity_id is required")
        self.identity_id = identity_id.strip()
        self._private_key = private_key
        self._public_key = public_key
        self.key_id = key_id

    @classmethod
    def generate(cls, *, identity_id: str = "ccr-workload") -> Ed25519SigningKey:
        """Create a fresh ephemeral Ed25519 key pair bound to *identity_id*."""
        private_key = Ed25519PrivateKey.generate()
        public_key = private_key.public_key()
        public_bytes = public_key.public_bytes(
            Encoding.Raw, PublicFormat.Raw
        )
        key_id = hashlib.sha256(public_bytes).hexdigest()[:16]
        return cls(
            identity_id=identity_id,
            private_key=private_key,
            public_key=public_key,
            key_id=key_id,
        )

    def sign_digest(self, manifest_digest: str) -> BundleSignature:
        digest = _normalize_manifest_digest(manifest_digest)
        signature = self._private_key.sign(digest.encode("ascii"))
        return BundleSignature(
            algorithm=SignatureAlgorithm.ED25519,
            identity_id=self.identity_id,
            key_id=self.key_id,
            signature_hex=signature.hex(),
            certificate_status="local_ed25519_no_cert",
        )

    def public_key_hex(self) -> str:
        """Return the raw Ed25519 public key bytes as lowercase hex."""
        return self._public_key.public_bytes(
            Encoding.Raw, PublicFormat.Raw
        ).hex()


class Ed25519TrustStore:
    """In-memory map of key_id -> Ed25519 public key for disconnected verification.

    Duck-types :meth:`SignatureTrustStore.verify(manifest_digest, signature)`
    so it can be handed to ``DisconnectedVerifier(..., trust_store=...)``.
    """

    def __init__(self) -> None:
        self._public_keys: dict[str, Ed25519PublicKey] = {}

    def add_public_key(self, *, key_id: str, public_key_hex: str) -> None:
        if not key_id or not key_id.strip():
            raise ValueError("key_id is required")
        raw = bytes.fromhex(public_key_hex)
        self._public_keys[key_id.strip()] = Ed25519PublicKey.from_public_bytes(raw)

    def add(self, key: Ed25519SigningKey) -> None:
        self.add_public_key(
            key_id=key.key_id, public_key_hex=key.public_key_hex()
        )

    def verify(self, manifest_digest: str, signature: BundleSignature) -> bool:
        if signature.algorithm != SignatureAlgorithm.ED25519:
            return False
        public_key = self._public_keys.get(signature.key_id)
        if public_key is None:
            return False
        digest = _normalize_manifest_digest(manifest_digest)
        try:
            public_key.verify(
                bytes.fromhex(signature.signature_hex),
                digest.encode("ascii"),
            )
        except (InvalidSignature, ValueError):
            return False
        return True
