"""Live provider-keys clear gate (wave-0 fail-closed).

Recording stub credential / live-smoke attempts is allowed for observability,
but recordings alone MUST NOT clear ``live_provider_keys_absent``. Clearing
requires the explicit evidence-backed API — which refuses incomplete / stub
evidence in wave-0 (ADP-001 / ADP-009).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from vulcan_continuum.qualification.readiness import (
    QualificationBlocker,
    QualificationReadinessError,
    qualification_blockers,
)

LIVE_PROVIDER_KEYS_BLOCKER_ID = "live_provider_keys_absent"


@dataclass(frozen=True)
class LiveKeySmokeAttempt:
    """One recorded live-provider key / smoke attempt."""

    attempt_id: str
    provider: str
    recorded_at: datetime
    secret_broker_path: str = ""
    smoke_passed: bool = False
    key_material_present: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.attempt_id.strip():
            raise ValueError("live-key attempt_id is required")
        if not self.provider.strip():
            raise ValueError("live-key provider is required")
        if self.recorded_at.tzinfo is None:
            raise ValueError("live-key recorded_at must be timezone-aware")

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt_id": self.attempt_id,
            "provider": self.provider,
            "recorded_at": self.recorded_at.isoformat(),
            "secret_broker_path": self.secret_broker_path,
            "smoke_passed": self.smoke_passed,
            "key_material_present": self.key_material_present,
            "notes": self.notes,
        }


@dataclass
class LiveKeyRegistry:
    """In-memory registry of live-key smoke attempts (does not clear blockers)."""

    _attempts: list[LiveKeySmokeAttempt] = field(default_factory=list)

    def record(self, attempt: LiveKeySmokeAttempt) -> LiveKeySmokeAttempt:
        """Record an attempt. Does not clear ``live_provider_keys_absent``."""
        self._attempts.append(attempt)
        return attempt

    def attempts(self) -> tuple[LiveKeySmokeAttempt, ...]:
        return tuple(self._attempts)

    def summary(self) -> dict[str, Any]:
        return {
            "recorded_count": len(self._attempts),
            "attempt_ids": [a.attempt_id for a in self._attempts],
            "clears_live_provider_keys_blocker": False,
            "blocker_id": LIVE_PROVIDER_KEYS_BLOCKER_ID,
            "note": (
                "recordings alone do not clear live_provider_keys_absent; "
                "use clear_live_provider_keys_with_evidence with complete evidence"
            ),
        }


def readiness_still_blocked_after_live_key_recordings(
    registry: LiveKeyRegistry,
    *,
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return readiness blockers; recordings never drop live-keys blocker."""
    _ = registry.attempts()
    blockers = qualification_blockers(extra_blockers=extra_blockers)
    if not any(b.blocker_id == LIVE_PROVIDER_KEYS_BLOCKER_ID for b in blockers):
        raise QualificationReadinessError(
            "live_provider_keys_absent blocker missing from readiness checklist; "
            "refusing accidental clear via registry recordings",
            reason="live_keys_blocker_missing",
            blockers=blockers,
        )
    return blockers


def clear_live_provider_keys_with_evidence(
    registry: LiveKeyRegistry,
    *,
    evidence: Mapping[str, Any] | None = None,
) -> list[QualificationBlocker]:
    """Explicit evidence-backed clearing API for ``live_provider_keys_absent``.

    Wave-0 stub: refuses unless evidence is complete. Registry recordings alone
    are never sufficient. Does not fake-clear blockers. Never accepts raw key
    material in ``evidence`` — only digests / attestations.
    """
    evidence = dict(evidence or {})
    attempts = registry.attempts()
    broker_attested = bool(evidence.get("secret_broker_attested"))
    smoke_digest = str(evidence.get("live_smoke_digest", "")).strip()
    provider_digest = str(evidence.get("provider_presence_digest", "")).strip()
    # Refuse if caller tried to pass raw secrets through the clear API.
    suspicious_secret_fields = [
        k
        for k in evidence
        if any(
            needle in str(k).lower()
            for needle in ("api_key", "apikey", "secret", "token", "password")
        )
        and k
        not in {
            "secret_broker_attested",
            "secret_broker_digest",
        }
    ]
    incomplete_reasons: list[str] = []
    if not attempts:
        incomplete_reasons.append("no_live_key_attempts_recorded")
    if not broker_attested:
        incomplete_reasons.append("secret_broker_not_attested")
    if not smoke_digest:
        incomplete_reasons.append("missing_live_smoke_digest")
    if not provider_digest:
        incomplete_reasons.append("missing_provider_presence_digest")
    if suspicious_secret_fields:
        incomplete_reasons.append(
            "refusing_raw_secret_fields:" + ",".join(sorted(suspicious_secret_fields))
        )
    incomplete = [
        a.attempt_id
        for a in attempts
        if (
            not a.secret_broker_path.strip()
            or not a.smoke_passed
            or not a.key_material_present
        )
    ]
    if incomplete:
        incomplete_reasons.append(f"incomplete_live_key_attempts:{','.join(incomplete)}")

    incomplete_reasons.append("wave0_stub_refuses_clear")

    blockers = qualification_blockers()
    raise QualificationReadinessError(
        "refusing to clear live_provider_keys_absent without complete evidence: "
        + "; ".join(incomplete_reasons),
        reason="live_keys_evidence_incomplete",
        blockers=blockers,
    )


def record_stub_live_key_attempt(
    registry: LiveKeyRegistry,
    *,
    attempt_id: str,
    provider: str = "xai",
    secret_broker_path: str = "",
    smoke_passed: bool = False,
    key_material_present: bool = False,
) -> LiveKeySmokeAttempt:
    """Helper to record a stub live-key attempt (does not clear blockers)."""
    return registry.record(
        LiveKeySmokeAttempt(
            attempt_id=attempt_id,
            provider=provider,
            recorded_at=datetime.now(timezone.utc),
            secret_broker_path=secret_broker_path,
            smoke_passed=smoke_passed,
            key_material_present=key_material_present,
        )
    )
