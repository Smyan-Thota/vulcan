"""Stub-oracle clear gate (wave-0 fail-closed).

Recording stub independent-oracle execution attempts is allowed for
observability, but recordings alone MUST NOT clear ``stub_oracle_only``.
Clearing requires the explicit evidence-backed API — which refuses
incomplete / stub evidence in wave-0 (RPR-005 / RPR-008).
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

STUB_ORACLE_BLOCKER_ID = "stub_oracle_only"


@dataclass(frozen=True)
class OracleExecutionAttempt:
    """One recorded independent-oracle execution attempt."""

    attempt_id: str
    oracle_id: str
    recorded_at: datetime
    execution_status: str = "not_executed"
    outside_worker_boundary: bool = False
    verdict_digest: str = ""
    hardcoded_success: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.attempt_id.strip():
            raise ValueError("oracle attempt_id is required")
        if not self.oracle_id.strip():
            raise ValueError("oracle_id is required")
        if self.recorded_at.tzinfo is None:
            raise ValueError("oracle recorded_at must be timezone-aware")

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt_id": self.attempt_id,
            "oracle_id": self.oracle_id,
            "recorded_at": self.recorded_at.isoformat(),
            "execution_status": self.execution_status,
            "outside_worker_boundary": self.outside_worker_boundary,
            "verdict_digest": self.verdict_digest,
            "hardcoded_success": self.hardcoded_success,
            "notes": self.notes,
        }


@dataclass
class OracleExecutionRegistry:
    """In-memory registry of oracle attempts (does not clear readiness blockers)."""

    _attempts: list[OracleExecutionAttempt] = field(default_factory=list)

    def record(self, attempt: OracleExecutionAttempt) -> OracleExecutionAttempt:
        """Record an attempt. Does not clear ``stub_oracle_only``."""
        self._attempts.append(attempt)
        return attempt

    def attempts(self) -> tuple[OracleExecutionAttempt, ...]:
        return tuple(self._attempts)

    def summary(self) -> dict[str, Any]:
        return {
            "recorded_count": len(self._attempts),
            "attempt_ids": [a.attempt_id for a in self._attempts],
            "clears_stub_oracle_blocker": False,
            "blocker_id": STUB_ORACLE_BLOCKER_ID,
            "note": (
                "recordings alone do not clear stub_oracle_only; "
                "use clear_stub_oracle_with_evidence with complete evidence"
            ),
        }


def readiness_still_blocked_after_oracle_recordings(
    registry: OracleExecutionRegistry,
    *,
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return readiness blockers; recordings never drop ``stub_oracle_only``."""
    _ = registry.attempts()
    blockers = qualification_blockers(extra_blockers=extra_blockers)
    if not any(b.blocker_id == STUB_ORACLE_BLOCKER_ID for b in blockers):
        raise QualificationReadinessError(
            "stub_oracle_only blocker missing from readiness checklist; "
            "refusing accidental clear via registry recordings",
            reason="oracle_blocker_missing",
            blockers=blockers,
        )
    return blockers


def clear_stub_oracle_with_evidence(
    registry: OracleExecutionRegistry,
    *,
    evidence: Mapping[str, Any] | None = None,
) -> list[QualificationBlocker]:
    """Explicit evidence-backed clearing API for ``stub_oracle_only``.

    Wave-0 stub: refuses unless evidence is complete. Registry recordings alone
    are never sufficient. Does not fake-clear blockers.
    """
    evidence = dict(evidence or {})
    attempts = registry.attempts()
    independent_attested = bool(evidence.get("independent_oracle_attested"))
    boundary_digest = str(evidence.get("outside_boundary_digest", "")).strip()
    execution_log_digest = str(evidence.get("execution_log_digest", "")).strip()
    incomplete_reasons: list[str] = []
    if not attempts:
        incomplete_reasons.append("no_oracle_attempts_recorded")
    if not independent_attested:
        incomplete_reasons.append("independent_oracle_not_attested")
    if not boundary_digest:
        incomplete_reasons.append("missing_outside_boundary_digest")
    if not execution_log_digest:
        incomplete_reasons.append("missing_execution_log_digest")
    incomplete = [
        a.attempt_id
        for a in attempts
        if (
            a.hardcoded_success
            or not a.outside_worker_boundary
            or not a.verdict_digest.strip()
            or a.execution_status.strip().lower() != "executed"
        )
    ]
    if incomplete:
        incomplete_reasons.append(f"incomplete_or_hardcoded_oracle_attempts:{','.join(incomplete)}")

    incomplete_reasons.append("wave0_stub_refuses_clear")

    blockers = qualification_blockers()
    raise QualificationReadinessError(
        "refusing to clear stub_oracle_only without complete evidence: "
        + "; ".join(incomplete_reasons),
        reason="oracle_evidence_incomplete",
        blockers=blockers,
    )


def record_stub_oracle_attempt(
    registry: OracleExecutionRegistry,
    *,
    attempt_id: str,
    oracle_id: str = "oracle-stub",
    execution_status: str = "not_executed",
    outside_worker_boundary: bool = False,
    verdict_digest: str = "",
    hardcoded_success: bool = False,
) -> OracleExecutionAttempt:
    """Helper to record a stub oracle attempt (does not clear blockers)."""
    return registry.record(
        OracleExecutionAttempt(
            attempt_id=attempt_id,
            oracle_id=oracle_id,
            recorded_at=datetime.now(timezone.utc),
            execution_status=execution_status,
            outside_worker_boundary=outside_worker_boundary,
            verdict_digest=verdict_digest,
            hardcoded_success=hardcoded_success,
        )
    )
