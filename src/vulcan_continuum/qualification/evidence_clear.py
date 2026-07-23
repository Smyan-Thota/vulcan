"""Evidence-completeness clear gate (wave-0 fail-closed).

Recording stub evidence-bundle / disconnected-verifier attempts is allowed for
observability, but recordings alone MUST NOT clear
``evidence_completeness_ungated``. Clearing requires the explicit
evidence-backed API — which refuses incomplete / stub evidence in wave-0.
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

EVIDENCE_COMPLETENESS_BLOCKER_ID = "evidence_completeness_ungated"


@dataclass(frozen=True)
class EvidenceGateAttempt:
    """One recorded evidence-completeness / sealed-bundle gate attempt."""

    attempt_id: str
    suite_id: str
    recorded_at: datetime
    sealed_bundle_digest: str = ""
    disconnected_verifier_digest: str = ""
    release_gate_passed: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.attempt_id.strip():
            raise ValueError("evidence attempt_id is required")
        if not self.suite_id.strip():
            raise ValueError("evidence suite_id is required")
        if self.recorded_at.tzinfo is None:
            raise ValueError("evidence recorded_at must be timezone-aware")

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt_id": self.attempt_id,
            "suite_id": self.suite_id,
            "recorded_at": self.recorded_at.isoformat(),
            "sealed_bundle_digest": self.sealed_bundle_digest,
            "disconnected_verifier_digest": self.disconnected_verifier_digest,
            "release_gate_passed": self.release_gate_passed,
            "notes": self.notes,
        }


@dataclass
class EvidenceGateRegistry:
    """In-memory registry of evidence-gate attempts (does not clear blockers)."""

    _attempts: list[EvidenceGateAttempt] = field(default_factory=list)

    def record(self, attempt: EvidenceGateAttempt) -> EvidenceGateAttempt:
        """Record an attempt. Does not clear ``evidence_completeness_ungated``."""
        self._attempts.append(attempt)
        return attempt

    def attempts(self) -> tuple[EvidenceGateAttempt, ...]:
        return tuple(self._attempts)

    def summary(self) -> dict[str, Any]:
        return {
            "recorded_count": len(self._attempts),
            "attempt_ids": [a.attempt_id for a in self._attempts],
            "clears_evidence_completeness_blocker": False,
            "blocker_id": EVIDENCE_COMPLETENESS_BLOCKER_ID,
            "note": (
                "recordings alone do not clear evidence_completeness_ungated; "
                "use clear_evidence_completeness_with_evidence with complete evidence"
            ),
        }


def readiness_still_blocked_after_evidence_recordings(
    registry: EvidenceGateRegistry,
    *,
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return readiness blockers; recordings never drop the evidence blocker."""
    _ = registry.attempts()
    blockers = qualification_blockers(extra_blockers=extra_blockers)
    if not any(b.blocker_id == EVIDENCE_COMPLETENESS_BLOCKER_ID for b in blockers):
        raise QualificationReadinessError(
            "evidence_completeness_ungated blocker missing from readiness checklist; "
            "refusing accidental clear via registry recordings",
            reason="evidence_blocker_missing",
            blockers=blockers,
        )
    return blockers


def clear_evidence_completeness_with_evidence(
    registry: EvidenceGateRegistry,
    *,
    evidence: Mapping[str, Any] | None = None,
) -> list[QualificationBlocker]:
    """Explicit evidence-backed clearing API for ``evidence_completeness_ungated``.

    Wave-0 stub: refuses unless evidence is complete. Registry recordings alone
    are never sufficient. Does not fake-clear blockers.
    """
    evidence = dict(evidence or {})
    attempts = registry.attempts()
    release_attested = bool(evidence.get("release_evidence_attested"))
    verifier_digest = str(evidence.get("disconnected_verifier_digest", "")).strip()
    sealed_digest = str(evidence.get("sealed_bundle_digest", "")).strip()
    incomplete_reasons: list[str] = []
    if not attempts:
        incomplete_reasons.append("no_evidence_gate_attempts_recorded")
    if not release_attested:
        incomplete_reasons.append("release_evidence_not_attested")
    if not verifier_digest:
        incomplete_reasons.append("missing_disconnected_verifier_digest")
    if not sealed_digest:
        incomplete_reasons.append("missing_sealed_bundle_digest")
    incomplete = [
        a.attempt_id
        for a in attempts
        if (
            not a.sealed_bundle_digest.strip()
            or not a.disconnected_verifier_digest.strip()
            or not a.release_gate_passed
        )
    ]
    if incomplete:
        incomplete_reasons.append(f"incomplete_evidence_attempts:{','.join(incomplete)}")

    incomplete_reasons.append("wave0_stub_refuses_clear")

    blockers = qualification_blockers()
    raise QualificationReadinessError(
        "refusing to clear evidence_completeness_ungated without complete evidence: "
        + "; ".join(incomplete_reasons),
        reason="evidence_gate_incomplete",
        blockers=blockers,
    )


def record_stub_evidence_gate_attempt(
    registry: EvidenceGateRegistry,
    *,
    attempt_id: str,
    suite_id: str = "release-evidence-stub",
    sealed_bundle_digest: str = "",
    disconnected_verifier_digest: str = "",
    release_gate_passed: bool = False,
) -> EvidenceGateAttempt:
    """Helper to record a stub evidence-gate attempt (does not clear blockers)."""
    return registry.record(
        EvidenceGateAttempt(
            attempt_id=attempt_id,
            suite_id=suite_id,
            recorded_at=datetime.now(timezone.utc),
            sealed_bundle_digest=sealed_bundle_digest,
            disconnected_verifier_digest=disconnected_verifier_digest,
            release_gate_passed=release_gate_passed,
        )
    )
