"""Caller-asserted actor_role attestation stub bound to PolicyReceipt digests."""

from __future__ import annotations

from dataclasses import dataclass

from vulcan_continuum.runtime.capability_broker import ActorRole


@dataclass(frozen=True)
class ActorRoleAttestation:
    """Residual stub: caller-asserted role bound to a policy input digest.

    This does not cryptographically verify identity. It only records that a
    caller asserted ``actor_role`` against a specific PolicyReceipt input
    digest so later audits can detect mismatch.
    """

    actor_role: ActorRole
    input_digest: str
    asserted_by: str
    residual: str = "caller_asserted"


class ActorRoleAttestationError(ValueError):
    """Raised when attestation inputs are missing or digests disagree."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


def attest_actor_role(
    *,
    actor_role: ActorRole,
    input_digest: str,
    asserted_by: str,
    expected_digest: str | None = None,
) -> ActorRoleAttestation:
    """Bind a caller-asserted actor_role to a PolicyReceipt input digest."""
    digest = input_digest.strip().lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ActorRoleAttestationError(
            "input_digest must be a 64-char hex SHA-256 digest",
            reason="invalid_digest",
        )
    if not asserted_by.strip():
        raise ActorRoleAttestationError("asserted_by is required", reason="missing_asserted_by")
    if expected_digest is not None and digest != expected_digest.strip().lower():
        raise ActorRoleAttestationError(
            "asserted actor_role digest does not match PolicyReceipt input_digest",
            reason="digest_mismatch",
        )
    return ActorRoleAttestation(
        actor_role=actor_role,
        input_digest=digest,
        asserted_by=asserted_by.strip(),
    )
