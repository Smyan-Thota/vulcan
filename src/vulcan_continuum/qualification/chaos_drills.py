"""Chaos / hostile-workload drill registry stub (wave-0 fail-closed).

Recording drills is allowed for observability, but recordings alone MUST NOT
clear the ``no_chaos_drills`` readiness blocker. Clearing requires the explicit
evidence-backed API — and that API refuses incomplete / stub evidence.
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

NO_CHAOS_DRILLS_BLOCKER_ID = "no_chaos_drills"


@dataclass(frozen=True)
class ChaosDrillRecord:
    """One recorded chaos / hostile-workload drill attempt."""

    drill_id: str
    scenario: str
    recorded_at: datetime
    policy_receipt_ids: tuple[str, ...] = ()
    objectives_met: bool = False
    unauthorized_effects: bool = False
    orphaned_workers: bool = False
    silent_evidence_loss: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.drill_id.strip():
            raise ValueError("chaos drill_id is required")
        if not self.scenario.strip():
            raise ValueError("chaos scenario is required")
        if self.recorded_at.tzinfo is None:
            raise ValueError("chaos recorded_at must be timezone-aware")

    def to_dict(self) -> dict[str, Any]:
        return {
            "drill_id": self.drill_id,
            "scenario": self.scenario,
            "recorded_at": self.recorded_at.isoformat(),
            "policy_receipt_ids": list(self.policy_receipt_ids),
            "objectives_met": self.objectives_met,
            "unauthorized_effects": self.unauthorized_effects,
            "orphaned_workers": self.orphaned_workers,
            "silent_evidence_loss": self.silent_evidence_loss,
            "notes": self.notes,
        }


@dataclass
class ChaosDrillRegistry:
    """In-memory registry of chaos drills (does not clear readiness blockers)."""

    _drills: list[ChaosDrillRecord] = field(default_factory=list)

    def record(self, drill: ChaosDrillRecord) -> ChaosDrillRecord:
        """Record a drill. Does not clear ``no_chaos_drills``."""
        self._drills.append(drill)
        return drill

    def drills(self) -> tuple[ChaosDrillRecord, ...]:
        return tuple(self._drills)

    def summary(self) -> dict[str, Any]:
        return {
            "recorded_count": len(self._drills),
            "drill_ids": [d.drill_id for d in self._drills],
            "clears_no_chaos_drills_blocker": False,
            "blocker_id": NO_CHAOS_DRILLS_BLOCKER_ID,
            "note": (
                "recordings alone do not clear no_chaos_drills; "
                "use clear_no_chaos_drills_with_evidence with complete evidence"
            ),
        }


def readiness_still_blocked_after_recordings(
    registry: ChaosDrillRegistry,
    *,
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return readiness blockers; recordings never drop ``no_chaos_drills``."""
    _ = registry.drills()  # intentional: recordings are ignored for clearing
    blockers = qualification_blockers(extra_blockers=extra_blockers)
    if not any(b.blocker_id == NO_CHAOS_DRILLS_BLOCKER_ID for b in blockers):
        raise QualificationReadinessError(
            "no_chaos_drills blocker missing from readiness checklist; "
            "refusing accidental clear via registry recordings",
            reason="chaos_blocker_missing",
            blockers=blockers,
        )
    return blockers


def clear_no_chaos_drills_with_evidence(
    registry: ChaosDrillRegistry,
    *,
    evidence: Mapping[str, Any] | None = None,
) -> list[QualificationBlocker]:
    """Explicit evidence-backed clearing API for ``no_chaos_drills``.

    Wave-0 stub: refuses unless evidence is complete and drills meet acceptance
    criteria. Registry recordings alone are never sufficient. Does not
    fake-clear blockers.
    """
    evidence = dict(evidence or {})
    drills = registry.drills()
    receipt_ids = tuple(
        str(r).strip()
        for r in (evidence.get("policy_receipt_ids") or ())
        if str(r).strip()
    )
    acceptance_attested = bool(evidence.get("ops_acceptance_attested"))
    verifier_digest = str(evidence.get("independent_verifier_digest", "")).strip()
    incomplete_reasons: list[str] = []
    if not drills:
        incomplete_reasons.append("no_drills_recorded")
    if not receipt_ids:
        incomplete_reasons.append("missing_policy_receipts")
    if not acceptance_attested:
        incomplete_reasons.append("ops_acceptance_not_attested")
    if not verifier_digest:
        incomplete_reasons.append("missing_independent_verifier_digest")
    unsafe = [
        d.drill_id
        for d in drills
        if (
            not d.objectives_met
            or d.unauthorized_effects
            or d.orphaned_workers
            or d.silent_evidence_loss
            or not d.policy_receipt_ids
        )
    ]
    if unsafe:
        incomplete_reasons.append(f"unsafe_or_incomplete_drills:{','.join(unsafe)}")

    # Wave-0: even "complete-looking" stubs lack a live acceptance gate; refuse.
    # Real clearing requires future non-stub evidence integration — never fake.
    incomplete_reasons.append("wave0_stub_refuses_clear")

    blockers = qualification_blockers()
    raise QualificationReadinessError(
        "refusing to clear no_chaos_drills without complete evidence: "
        + "; ".join(incomplete_reasons),
        reason="chaos_evidence_incomplete",
        blockers=blockers,
    )


def record_stub_chaos_drill(
    registry: ChaosDrillRegistry,
    *,
    drill_id: str,
    scenario: str,
    policy_receipt_ids: Sequence[str] = (),
    objectives_met: bool = False,
) -> ChaosDrillRecord:
    """Helper to record a stub drill at utcnow (still does not clear blockers)."""
    return registry.record(
        ChaosDrillRecord(
            drill_id=drill_id,
            scenario=scenario,
            recorded_at=datetime.now(timezone.utc),
            policy_receipt_ids=tuple(policy_receipt_ids),
            objectives_met=objectives_met,
        )
    )
