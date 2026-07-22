"""Emergency exception expiration and claim-strength bounds (CLM-008)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

CLM008_REQUIREMENT_ID = "CLM-008"


class EmergencyExceptionError(ValueError):
    """Raised when emergency exceptions violate CLM-008 (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = CLM008_REQUIREMENT_ID


class ClaimStrength(str, Enum):
    """Ordered claim strength levels (lower index = weaker)."""

    ANECDOTE = "anecdote"
    EXPLORATORY = "exploratory"
    OPERATIONAL = "operational"
    QUALIFIED_RELEASE = "qualified_release"


_STRENGTH_RANK: dict[ClaimStrength, int] = {
    ClaimStrength.ANECDOTE: 0,
    ClaimStrength.EXPLORATORY: 1,
    ClaimStrength.OPERATIONAL: 2,
    ClaimStrength.QUALIFIED_RELEASE: 3,
}


@dataclass(frozen=True)
class EmergencyException:
    """Time-bounded emergency exception with evidence-bounded claim strength."""

    exception_id: str
    scope: str
    rationale: str
    approving_authority: str
    compensating_controls: tuple[str, ...]
    expires_at: datetime
    evidence_supported_strength: ClaimStrength
    authorized_claim_strength: ClaimStrength
    prohibited_claims: tuple[str, ...] = ()
    requirement_id: str = CLM008_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.exception_id.strip():
            raise EmergencyExceptionError(
                "CLM-008 exception_id is required",
                reason="missing_exception_id",
            )
        if not self.scope.strip() or not self.rationale.strip():
            raise EmergencyExceptionError(
                "CLM-008 scope and rationale are required",
                reason="incomplete_exception",
            )
        if not self.approving_authority.strip():
            raise EmergencyExceptionError(
                "CLM-008 approving_authority is required",
                reason="missing_authority",
            )
        if not self.compensating_controls:
            raise EmergencyExceptionError(
                "CLM-008 compensating_controls are required",
                reason="missing_compensating_controls",
            )
        if self.expires_at.tzinfo is None:
            raise EmergencyExceptionError(
                "CLM-008 expires_at must be timezone-aware",
                reason="naive_expiration",
            )


@dataclass
class EmergencyExceptionRegistry:
    """Registry that auto-expires exceptions (CLM-008)."""

    exceptions: list[EmergencyException] = field(default_factory=list)
    requirement_id: str = CLM008_REQUIREMENT_ID

    def register(self, exception: EmergencyException) -> None:
        refuse_stronger_than_evidence(exception)
        self.exceptions.append(exception)

    def active(self, *, now: datetime | None = None) -> list[EmergencyException]:
        clock = now or datetime.now(timezone.utc)
        return [exc for exc in self.exceptions if not is_expired(exc, now=clock)]


def _as_strength(value: ClaimStrength | str) -> ClaimStrength:
    if isinstance(value, ClaimStrength):
        return value
    try:
        return ClaimStrength(str(value).strip().lower())
    except ValueError as exc:
        raise EmergencyExceptionError(
            f"CLM-008 unknown claim strength: {value!r}",
            reason="unknown_strength",
        ) from exc


def is_expired(
    exception: EmergencyException | Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> bool:
    """CLM-008: emergency exceptions expire automatically."""
    clock = now or datetime.now(timezone.utc)
    if isinstance(exception, EmergencyException):
        expires = exception.expires_at
    else:
        raw = exception.get("expires_at")
        if isinstance(raw, datetime):
            expires = raw
        else:
            expires = datetime.fromisoformat(str(raw))
    if expires.tzinfo is None:
        raise EmergencyExceptionError(
            "CLM-008 expires_at must be timezone-aware",
            reason="naive_expiration",
        )
    return clock >= expires


def refuse_stronger_than_evidence(
    exception: EmergencyException | Mapping[str, Any] | None,
) -> None:
    """CLM-008: exception MUST NOT authorize stronger claims than evidence supports."""
    if exception is None:
        raise EmergencyExceptionError(
            "CLM-008 requires an emergency exception record",
            reason="missing_exception",
        )
    if isinstance(exception, EmergencyException):
        evidence = exception.evidence_supported_strength
        authorized = exception.authorized_claim_strength
        exception_id = exception.exception_id
    else:
        evidence = _as_strength(str(exception.get("evidence_supported_strength", "")))
        authorized = _as_strength(str(exception.get("authorized_claim_strength", "")))
        exception_id = str(exception.get("exception_id", ""))
    if _STRENGTH_RANK[authorized] > _STRENGTH_RANK[evidence]:
        raise EmergencyExceptionError(
            f"CLM-008 exception {exception_id!r} authorizes {authorized.value} "
            f"but evidence only supports {evidence.value}",
            reason="stronger_than_evidence",
        )


def refuse_expired_exception_authorization(
    exception: EmergencyException | Mapping[str, Any],
    *,
    now: datetime | None = None,
    authorizing_claim: bool,
) -> None:
    """CLM-008: expired exceptions MUST NOT authorize claims."""
    if authorizing_claim and is_expired(exception, now=now):
        exception_id = (
            exception.exception_id
            if isinstance(exception, EmergencyException)
            else str(exception.get("exception_id", ""))
        )
        raise EmergencyExceptionError(
            f"CLM-008 exception {exception_id!r} has expired and cannot authorize claims",
            reason="expired_exception",
        )


def require_emergency_exception_bounds(
    exception: EmergencyException | Mapping[str, Any] | None,
    *,
    now: datetime | None = None,
    authorizing_claim: bool = False,
) -> dict[str, Any]:
    """CLM-008: validate expiration and evidence-bounded claim strength."""
    if exception is None:
        raise EmergencyExceptionError(
            "CLM-008 requires an emergency exception record",
            reason="missing_exception",
        )
    if isinstance(exception, Mapping):
        parsed = EmergencyException(
            exception_id=str(exception.get("exception_id", "")),
            scope=str(exception.get("scope", "")),
            rationale=str(exception.get("rationale", "")),
            approving_authority=str(exception.get("approving_authority", "")),
            compensating_controls=tuple(
                str(c) for c in (exception.get("compensating_controls") or ())
            ),
            expires_at=(
                exception["expires_at"]
                if isinstance(exception.get("expires_at"), datetime)
                else datetime.fromisoformat(str(exception.get("expires_at", "")))
            ),
            evidence_supported_strength=_as_strength(
                str(exception.get("evidence_supported_strength", ""))
            ),
            authorized_claim_strength=_as_strength(
                str(exception.get("authorized_claim_strength", ""))
            ),
            prohibited_claims=tuple(
                str(c) for c in (exception.get("prohibited_claims") or ())
            ),
        )
    else:
        parsed = exception
    refuse_stronger_than_evidence(parsed)
    refuse_expired_exception_authorization(
        parsed,
        now=now,
        authorizing_claim=authorizing_claim,
    )
    expired = is_expired(parsed, now=now)
    return {
        "requirement_id": CLM008_REQUIREMENT_ID,
        "exception_id": parsed.exception_id,
        "expired": expired,
        "evidence_supported_strength": parsed.evidence_supported_strength.value,
        "authorized_claim_strength": parsed.authorized_claim_strength.value,
        "within_evidence_bounds": True,
        "qualified": False,
    }


def require_exceptions_auto_expire(
    exceptions: Sequence[EmergencyException | Mapping[str, Any]] | None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """CLM-008: every exception must have an enforceable expiration."""
    if exceptions is None or not exceptions:
        raise EmergencyExceptionError(
            "CLM-008 requires emergency exception records to validate",
            reason="missing_exceptions",
        )
    payloads = [
        require_emergency_exception_bounds(exc, now=now, authorizing_claim=False)
        for exc in exceptions
    ]
    return {
        "requirement_id": CLM008_REQUIREMENT_ID,
        "exception_count": len(payloads),
        "expired_count": sum(1 for p in payloads if p["expired"]),
        "active_count": sum(1 for p in payloads if not p["expired"]),
        "qualified": False,
    }
