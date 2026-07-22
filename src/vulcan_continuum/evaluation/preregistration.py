"""Release-level experiment preregistration before outcome inspection (EVL-001)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from vulcan_continuum.treatment_guard import TREATMENT_OUTCOME_KEYS

EVL001_REQUIREMENT_ID = "EVL-001"


class PreregistrationError(ValueError):
    """Raised when preregistration invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL001_REQUIREMENT_ID


@dataclass(frozen=True)
class ExperimentPreregistration:
    """Preregistered release-level experiment declaration (no treatment outcomes)."""

    experiment_id: str
    analysis_plan_id: str
    registered_at: datetime
    hypotheses: tuple[str, ...] = field(default_factory=tuple)
    primary_endpoints: tuple[str, ...] = field(default_factory=tuple)
    treatment_outcomes_inspected: bool = False
    requirement_id: str = EVL001_REQUIREMENT_ID


def require_preregistration(
    registration: ExperimentPreregistration | Mapping[str, Any] | None,
) -> ExperimentPreregistration:
    """EVL-001: fail closed when release-level preregistration is missing/incomplete."""
    if registration is None:
        raise PreregistrationError(
            "EVL-001 requires release-level experiment preregistration",
            reason="missing_preregistration",
        )
    if isinstance(registration, Mapping):
        for key in registration:
            if key in TREATMENT_OUTCOME_KEYS:
                raise PreregistrationError(
                    f"EVL-001 preregistration must not include treatment outcome "
                    f"field: {key}",
                    reason="treatment_outcome_in_preregistration",
                )
        registered_raw = registration.get("registered_at")
        if isinstance(registered_raw, datetime):
            registered_at = registered_raw
        elif registered_raw is None:
            raise PreregistrationError(
                "EVL-001 registered_at is required",
                reason="incomplete_preregistration",
            )
        else:
            registered_at = datetime.fromisoformat(
                str(registered_raw).replace("Z", "+00:00")
            )
        registration = ExperimentPreregistration(
            experiment_id=str(registration.get("experiment_id", "")).strip(),
            analysis_plan_id=str(registration.get("analysis_plan_id", "")).strip(),
            registered_at=registered_at,
            hypotheses=tuple(
                str(h).strip()
                for h in registration.get("hypotheses", ())
                if str(h).strip()
            ),
            primary_endpoints=tuple(
                str(e).strip()
                for e in registration.get("primary_endpoints", ())
                if str(e).strip()
            ),
            treatment_outcomes_inspected=bool(
                registration.get("treatment_outcomes_inspected", False)
            ),
        )
    if not registration.experiment_id.strip():
        raise PreregistrationError(
            "EVL-001 experiment_id is required",
            reason="incomplete_preregistration",
        )
    if not registration.analysis_plan_id.strip():
        raise PreregistrationError(
            "EVL-001 analysis_plan_id is required",
            reason="incomplete_preregistration",
        )
    if not registration.hypotheses:
        raise PreregistrationError(
            "EVL-001 requires at least one preregistered hypothesis",
            reason="incomplete_preregistration",
        )
    if not registration.primary_endpoints:
        raise PreregistrationError(
            "EVL-001 requires at least one primary endpoint",
            reason="incomplete_preregistration",
        )
    if registration.registered_at.tzinfo is None:
        raise PreregistrationError(
            "EVL-001 registered_at must be timezone-aware",
            reason="incomplete_preregistration",
        )
    return registration


def refuse_outcome_inspection_before_preregistration(
    *,
    preregistered: bool,
    treatment_outcomes_inspected: bool,
) -> None:
    """EVL-001: fail closed when outcomes are inspected without preregistration."""
    if treatment_outcomes_inspected and not preregistered:
        raise PreregistrationError(
            "EVL-001 refuses treatment outcome inspection before preregistration",
            reason="outcome_before_preregistration",
        )


def assert_preregistered_before_outcome_inspection(
    registration: ExperimentPreregistration | None,
    *,
    now: datetime | None = None,
    inspecting_outcomes: bool = False,
) -> dict[str, Any]:
    """EVL-001: gate outcome inspection on a completed preregistration."""
    reg = require_preregistration(registration)
    clock = now or datetime.now(timezone.utc)
    if inspecting_outcomes or reg.treatment_outcomes_inspected:
        if clock < reg.registered_at:
            raise PreregistrationError(
                "EVL-001 outcome inspection timestamp precedes preregistration",
                reason="outcome_before_preregistration",
            )
        refuse_outcome_inspection_before_preregistration(
            preregistered=True,
            treatment_outcomes_inspected=True,
        )
    return {
        "requirement_id": EVL001_REQUIREMENT_ID,
        "experiment_id": reg.experiment_id,
        "analysis_plan_id": reg.analysis_plan_id,
        "registered_at": reg.registered_at.isoformat(),
        "hypotheses": list(reg.hypotheses),
        "primary_endpoints": list(reg.primary_endpoints),
        "preregistered": True,
        "outcomes_inspectable": True,
    }


def preregistration_payload(
    registration: ExperimentPreregistration,
) -> dict[str, Any]:
    """Serialize a validated EVL-001 preregistration."""
    return assert_preregistered_before_outcome_inspection(
        registration,
        inspecting_outcomes=False,
    )
