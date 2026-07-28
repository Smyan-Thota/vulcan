"""Local workload-identity signing stubs (PRV-003/004 start).

Uses HMAC-SHA256 with ephemeral local test keys only. Never commit real
secrets; production workload identity and certificate freshness are out of
scope for this stub.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from enum import Enum
from typing import Any, Mapping

from pydantic import BaseModel, Field, field_validator


class SignatureStatus(str, Enum):
    """Outcome of signature checks during disconnected verification."""

    ABSENT = "absent"
    VALID = "valid"


class SignatureAlgorithm(str, Enum):
    HMAC_SHA256 = "hmac-sha256"
    ED25519 = "ed25519"


class BundleSignature(BaseModel):
    """Detached signature over a sealed ``manifest_digest``.

    PRV-004: a valid signature establishes integrity and claimed identity
    binding for local test keys only. Authorization, certificate/log
    requirements, and freshness remain explicitly unchecked in this stub.
    """

    algorithm: SignatureAlgorithm = SignatureAlgorithm.HMAC_SHA256
    identity_id: str
    key_id: str
    signature_hex: str
    authorization_status: str = "unchecked"
    certificate_status: str = "local_test_key_no_cert"
    freshness_status: str = "not_checked"

    @field_validator("identity_id", "key_id")
    @classmethod
    def _non_empty(cls, value: str, info: Any) -> str:
        if not value or not value.strip():
            raise ValueError(f"{info.field_name} is required")
        return value.strip()

    @field_validator("signature_hex")
    @classmethod
    def _hex_sig(cls, value: str) -> str:
        lowered = value.lower()
        if len(lowered) not in (64, 128) or any(
            c not in "0123456789abcdef" for c in lowered
        ):
            raise ValueError(
                "signature_hex must be 64 or 128 lowercase hex chars"
            )
        return lowered


class LocalTestSigningKey:
    """Ephemeral HMAC key material for local/unit tests only.

    Generate with :meth:`generate`. Do not hard-code or commit secrets.
    """

    def __init__(
        self,
        *,
        identity_id: str,
        key_id: str,
        secret: bytes,
    ) -> None:
        if not identity_id.strip():
            raise ValueError("identity_id is required")
        if not key_id.strip():
            raise ValueError("key_id is required")
        if len(secret) < 32:
            raise ValueError("HMAC secret must be at least 32 bytes")
        self.identity_id = identity_id.strip()
        self.key_id = key_id.strip()
        self._secret = secret

    @classmethod
    def generate(
        cls,
        *,
        identity_id: str = "local-test-workload",
        key_id: str | None = None,
    ) -> LocalTestSigningKey:
        """Create a fresh ephemeral test key (never reuse across fixtures)."""
        material = secrets.token_bytes(32)
        derived_key_id = key_id or hashlib.sha256(material).hexdigest()[:16]
        return cls(
            identity_id=identity_id,
            key_id=derived_key_id,
            secret=material,
        )

    def sign_digest(self, manifest_digest: str) -> BundleSignature:
        digest = _normalize_digest(manifest_digest)
        signature_hex = hmac.new(
            self._secret,
            _signing_payload(digest, self.identity_id, self.key_id),
            hashlib.sha256,
        ).hexdigest()
        return BundleSignature(
            algorithm=SignatureAlgorithm.HMAC_SHA256,
            identity_id=self.identity_id,
            key_id=self.key_id,
            signature_hex=signature_hex,
        )

    def verify_digest(
        self,
        manifest_digest: str,
        signature_hex: str,
        *,
        identity_id: str | None = None,
        key_id: str | None = None,
    ) -> bool:
        bound_identity = identity_id if identity_id is not None else self.identity_id
        bound_key = key_id if key_id is not None else self.key_id
        digest = _normalize_digest(manifest_digest)
        expected = hmac.new(
            self._secret,
            _signing_payload(digest, bound_identity, bound_key),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature_hex.lower())

    def verification_entry(self) -> tuple[str, bytes]:
        """Return ``(key_id, secret)`` for building a trust map in tests."""
        return self.key_id, self._secret


class SignatureTrustStore:
    """In-memory map of key_id -> HMAC secret for disconnected verification."""

    def __init__(self, keys: Mapping[str, bytes] | None = None) -> None:
        self._keys: dict[str, bytes] = dict(keys or {})

    def add(self, key: LocalTestSigningKey) -> None:
        key_id, secret = key.verification_entry()
        self._keys[key_id] = secret

    def verify(self, manifest_digest: str, signature: BundleSignature) -> bool:
        if signature.algorithm != SignatureAlgorithm.HMAC_SHA256:
            return False
        secret = self._keys.get(signature.key_id)
        if secret is None:
            return False
        verifier = LocalTestSigningKey(
            identity_id=signature.identity_id,
            key_id=signature.key_id,
            secret=secret,
        )
        return verifier.verify_digest(
            manifest_digest,
            signature.signature_hex,
            identity_id=signature.identity_id,
            key_id=signature.key_id,
        )

    @property
    def key_ids(self) -> frozenset[str]:
        return frozenset(self._keys)


def _normalize_digest(value: str) -> str:
    lowered = value.lower()
    if len(lowered) != 64 or any(c not in "0123456789abcdef" for c in lowered):
        raise ValueError("manifest_digest must be 64-char lowercase hex SHA-256")
    return lowered


def _len_prefixed(value: str) -> bytes:
    """UTF-8 length-prefixed field (prevents delimiter ambiguity)."""
    raw = value.encode("utf-8")
    return f"{len(raw)}:".encode("ascii") + raw


def _signing_payload(manifest_digest: str, identity_id: str, key_id: str) -> bytes:
    """Canonical bytes signed by HMAC (R-007: bind identity metadata).

    Fields are length-prefixed so ``identity_id`` / ``key_id`` values containing
    ``:`` cannot be reinterpreted as a different identity binding.
    """
    digest = _normalize_digest(manifest_digest)
    return b"v1|" + _len_prefixed(digest) + _len_prefixed(identity_id) + _len_prefixed(key_id)


class BundleVerificationResult(BaseModel):
    """Disconnected verification outcome including signature status."""

    signature_status: SignatureStatus
    notes: list[str] = Field(default_factory=list)
