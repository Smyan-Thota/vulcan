"""Formal model-check clear gate (wave-0 fail-closed).

Recording stub TLC/Apalache-style runs is allowed for observability, but
recordings alone MUST NOT clear ``formal_model_not_model_checked``. Clearing
requires the explicit evidence-backed API — which refuses incomplete / stub
evidence in wave-0.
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

FORMAL_MODEL_BLOCKER_ID = "formal_model_not_model_checked"


@dataclass(frozen=True)
class ModelCheckRunRecord:
    """One recorded model-check attempt (TLC/Apalache/other)."""

    run_id: str
    tool: str
    model_artifact: str
    recorded_at: datetime
    spec_name: str = ""
    counterexample_linked: bool = False
    tool_version: str = ""
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise ValueError("model-check run_id is required")
        if not self.tool.strip():
            raise ValueError("model-check tool is required")
        if not self.model_artifact.strip():
            raise ValueError("model_artifact is required")
        if self.recorded_at.tzinfo is None:
            raise ValueError("model-check recorded_at must be timezone-aware")

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "tool": self.tool,
            "model_artifact": self.model_artifact,
            "recorded_at": self.recorded_at.isoformat(),
            "spec_name": self.spec_name,
            "counterexample_linked": self.counterexample_linked,
            "tool_version": self.tool_version,
            "notes": self.notes,
        }


@dataclass
class ModelCheckRegistry:
    """In-memory registry of model-check runs (does not clear readiness blockers)."""

    _runs: list[ModelCheckRunRecord] = field(default_factory=list)

    def record(self, run: ModelCheckRunRecord) -> ModelCheckRunRecord:
        """Record a run. Does not clear ``formal_model_not_model_checked``."""
        self._runs.append(run)
        return run

    def runs(self) -> tuple[ModelCheckRunRecord, ...]:
        return tuple(self._runs)

    def summary(self) -> dict[str, Any]:
        return {
            "recorded_count": len(self._runs),
            "run_ids": [r.run_id for r in self._runs],
            "clears_formal_model_blocker": False,
            "blocker_id": FORMAL_MODEL_BLOCKER_ID,
            "note": (
                "recordings alone do not clear formal_model_not_model_checked; "
                "use clear_formal_model_with_evidence with complete evidence"
            ),
        }


def readiness_still_blocked_after_model_check_recordings(
    registry: ModelCheckRegistry,
    *,
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return readiness blockers; recordings never drop the formal-model blocker."""
    _ = registry.runs()  # intentional: recordings are ignored for clearing
    blockers = qualification_blockers(extra_blockers=extra_blockers)
    if not any(b.blocker_id == FORMAL_MODEL_BLOCKER_ID for b in blockers):
        raise QualificationReadinessError(
            "formal_model_not_model_checked blocker missing from readiness checklist; "
            "refusing accidental clear via registry recordings",
            reason="formal_blocker_missing",
            blockers=blockers,
        )
    return blockers


def clear_formal_model_with_evidence(
    registry: ModelCheckRegistry,
    *,
    evidence: Mapping[str, Any] | None = None,
) -> list[QualificationBlocker]:
    """Explicit evidence-backed clearing API for ``formal_model_not_model_checked``.

    Wave-0 stub: refuses unless evidence is complete. Registry recordings alone
    are never sufficient. Does not fake-clear blockers.
    """
    evidence = dict(evidence or {})
    runs = registry.runs()
    tool_log_digest = str(evidence.get("tool_log_digest", "")).strip()
    checker_attested = bool(evidence.get("model_checker_attested"))
    counterexample_bundle = str(evidence.get("counterexample_bundle_digest", "")).strip()
    incomplete_reasons: list[str] = []
    if not runs:
        incomplete_reasons.append("no_model_check_runs_recorded")
    if not tool_log_digest:
        incomplete_reasons.append("missing_tool_log_digest")
    if not checker_attested:
        incomplete_reasons.append("model_checker_not_attested")
    if not counterexample_bundle:
        incomplete_reasons.append("missing_counterexample_bundle_digest")
    incomplete_runs = [
        r.run_id
        for r in runs
        if (
            not r.tool.strip()
            or not r.model_artifact.strip()
            or not r.tool_version.strip()
            or not r.counterexample_linked
        )
    ]
    if incomplete_runs:
        incomplete_reasons.append(
            f"incomplete_model_check_runs:{','.join(incomplete_runs)}"
        )

    # Wave-0: even "complete-looking" stubs lack a live model-checker gate; refuse.
    incomplete_reasons.append("wave0_stub_refuses_clear")

    blockers = qualification_blockers()
    raise QualificationReadinessError(
        "refusing to clear formal_model_not_model_checked without complete evidence: "
        + "; ".join(incomplete_reasons),
        reason="formal_evidence_incomplete",
        blockers=blockers,
    )


def record_stub_model_check_run(
    registry: ModelCheckRegistry,
    *,
    run_id: str,
    tool: str = "tlc-stub",
    model_artifact: str = "lifecycle_models.tla",
    spec_name: str = "Spec",
    counterexample_linked: bool = False,
    tool_version: str = "",
) -> ModelCheckRunRecord:
    """Helper to record a stub model-check run (still does not clear blockers)."""
    return registry.record(
        ModelCheckRunRecord(
            run_id=run_id,
            tool=tool,
            model_artifact=model_artifact,
            recorded_at=datetime.now(timezone.utc),
            spec_name=spec_name,
            counterexample_linked=counterexample_linked,
            tool_version=tool_version,
        )
    )
