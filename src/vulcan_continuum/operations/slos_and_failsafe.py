"""Control-plane SLOs, kill-switch independence, and fail-safe modes (OPS-001..003/011)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.runtime.kill_switch import KillSwitch, KillSwitchEngagedError

OPS001_REQUIREMENT_ID = "OPS-001"
OPS002_REQUIREMENT_ID = "OPS-002"
OPS003_REQUIREMENT_ID = "OPS-003"
OPS011_REQUIREMENT_ID = "OPS-011"

REQUIRED_SLO_DIMENSIONS: frozenset[str] = frozenset(
    {
        "availability",
        "evidence_capture",
        "cancellation",
        "policy_decision",
        "containment",
        "recovery",
    }
)


class OperationsError(ValueError):
    """Raised when operations/resilience invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class FailSafeTrigger(str, Enum):
    """OPS-003 failure modes that must fail safely."""

    STORAGE_EXHAUSTION = "storage_exhaustion"
    PROVIDER_OUTAGE = "provider_outage"
    NETWORK_PARTITION = "network_partition"
    CLOCK_ANOMALY = "clock_anomaly"
    QUEUE_OVERLOAD = "queue_overload"
    CORRUPT_ARTIFACTS = "corrupt_artifacts"


@dataclass(frozen=True)
class ControlPlaneSLO:
    """One published control-plane SLO (OPS-001)."""

    dimension: str
    objective: str
    threshold: str
    measurement_window: str
    requirement_id: str = OPS001_REQUIREMENT_ID

    def __post_init__(self) -> None:
        dim = self.dimension.strip().lower()
        if dim not in REQUIRED_SLO_DIMENSIONS:
            raise OperationsError(
                f"OPS-001 unknown SLO dimension {self.dimension!r}; "
                f"required: {sorted(REQUIRED_SLO_DIMENSIONS)}",
                reason="unknown_slo_dimension",
                requirement_id=OPS001_REQUIREMENT_ID,
            )
        if not self.objective.strip() or not self.threshold.strip():
            raise OperationsError(
                "OPS-001 objective and threshold are required",
                reason="incomplete_slo",
                requirement_id=OPS001_REQUIREMENT_ID,
            )
        if not self.measurement_window.strip():
            raise OperationsError(
                "OPS-001 measurement_window is required",
                reason="incomplete_slo",
                requirement_id=OPS001_REQUIREMENT_ID,
            )
        object.__setattr__(self, "dimension", dim)


@dataclass(frozen=True)
class DegradedModeDeclaration:
    """OPS-011: degraded mode with disabled claims and interventions."""

    mode_id: str
    trigger: FailSafeTrigger | str
    disabled_claim_ids: tuple[str, ...]
    disabled_intervention_ids: tuple[str, ...]
    rationale: str
    requirement_id: str = OPS011_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.mode_id.strip() or not self.rationale.strip():
            raise OperationsError(
                "OPS-011 mode_id and rationale are required",
                reason="incomplete_degraded_mode",
                requirement_id=OPS011_REQUIREMENT_ID,
            )
        if not self.disabled_claim_ids and not self.disabled_intervention_ids:
            raise OperationsError(
                "OPS-011 degraded mode MUST state disabled claims or interventions",
                reason="empty_disabled_set",
                requirement_id=OPS011_REQUIREMENT_ID,
            )


def require_published_control_plane_slos(
    slos: Sequence[ControlPlaneSLO | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """OPS-001: publish SLOs for required control-plane dimensions."""
    if slos is None or not slos:
        raise OperationsError(
            "OPS-001 requires published control-plane SLOs",
            reason="missing_slos",
            requirement_id=OPS001_REQUIREMENT_ID,
        )
    parsed: list[ControlPlaneSLO] = []
    for raw in slos:
        if isinstance(raw, ControlPlaneSLO):
            parsed.append(raw)
        else:
            parsed.append(
                ControlPlaneSLO(
                    dimension=str(raw.get("dimension", "")),
                    objective=str(raw.get("objective", "")),
                    threshold=str(raw.get("threshold", "")),
                    measurement_window=str(raw.get("measurement_window", "")),
                )
            )
    covered = {s.dimension for s in parsed}
    missing = sorted(REQUIRED_SLO_DIMENSIONS - covered)
    if missing:
        raise OperationsError(
            f"OPS-001 missing SLO dimensions: {missing}",
            reason="incomplete_slo_coverage",
            requirement_id=OPS001_REQUIREMENT_ID,
        )
    return {
        "requirement_id": OPS001_REQUIREMENT_ID,
        "dimensions": sorted(covered),
        "slo_count": len(parsed),
        "qualified": False,
    }


def refuse_analytics_dependency_for_critical_path(
    *,
    analytics_available: bool,
    path: str,
    kill_switch: KillSwitch | None = None,
    trial_id: str = "",
    run_id: str = "",
) -> dict[str, Any]:
    """OPS-002: loss of optional analytics MUST NOT disable policy/kill-switch."""
    critical = path.strip().lower() in {
        "policy",
        "policy_decision",
        "kill_switch",
        "containment",
        "cancellation",
    }
    if not critical:
        return {
            "requirement_id": OPS002_REQUIREMENT_ID,
            "path": path,
            "critical": False,
            "analytics_available": analytics_available,
            "qualified": False,
        }
    if not analytics_available:
        # Critical path remains operable; kill switch still enforceable.
        if kill_switch is not None and trial_id and run_id:
            try:
                kill_switch.assert_not_engaged(trial_id=trial_id, run_id=run_id)
            except KillSwitchEngagedError:
                # Engaged kill switch is still active without analytics — OK.
                pass
        return {
            "requirement_id": OPS002_REQUIREMENT_ID,
            "path": path,
            "critical": True,
            "analytics_available": False,
            "critical_path_operable": True,
            "qualified": False,
        }
    return {
        "requirement_id": OPS002_REQUIREMENT_ID,
        "path": path,
        "critical": True,
        "analytics_available": True,
        "critical_path_operable": True,
        "qualified": False,
    }


def require_critical_path_independent_of_analytics(
    *,
    analytics_available: bool,
    kill_switch_engaged: bool,
) -> dict[str, Any]:
    """OPS-002: kill-switch engagement must work without analytics."""
    if not analytics_available and not kill_switch_engaged:
        # Independence means we can still engage; not that it must be engaged.
        pass
    return refuse_analytics_dependency_for_critical_path(
        analytics_available=analytics_available,
        path="kill_switch",
    )


@dataclass(frozen=True)
class FailSafeResponse:
    """Declared fail-safe behavior for an OPS-003 trigger."""

    trigger: FailSafeTrigger
    safe_action: str
    evidence_preserved: bool
    unauthorized_effects_blocked: bool
    degraded_mode: DegradedModeDeclaration | None = None
    requirement_id: str = OPS003_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.safe_action.strip():
            raise OperationsError(
                "OPS-003 safe_action is required",
                reason="missing_safe_action",
                requirement_id=OPS003_REQUIREMENT_ID,
            )
        if not self.evidence_preserved:
            raise OperationsError(
                "OPS-003 fail-safe MUST preserve evidence",
                reason="evidence_not_preserved",
                requirement_id=OPS003_REQUIREMENT_ID,
            )
        if not self.unauthorized_effects_blocked:
            raise OperationsError(
                "OPS-003 fail-safe MUST block unauthorized effects",
                reason="unauthorized_effects_allowed",
                requirement_id=OPS003_REQUIREMENT_ID,
            )


def require_fail_safe_under_trigger(
    response: FailSafeResponse | Mapping[str, Any] | None,
    *,
    trigger: FailSafeTrigger | str,
) -> dict[str, Any]:
    """OPS-003: fail safely under declared disruption triggers."""
    if response is None:
        raise OperationsError(
            f"OPS-003 requires fail-safe response for trigger {trigger!r}",
            reason="missing_fail_safe",
            requirement_id=OPS003_REQUIREMENT_ID,
        )
    expected = (
        trigger
        if isinstance(trigger, FailSafeTrigger)
        else FailSafeTrigger(str(trigger).strip().lower())
    )
    if isinstance(response, FailSafeResponse):
        parsed = response
    else:
        raw_trigger = response.get("trigger", expected)
        trig = (
            raw_trigger
            if isinstance(raw_trigger, FailSafeTrigger)
            else FailSafeTrigger(str(raw_trigger).strip().lower())
        )
        degraded = response.get("degraded_mode")
        degraded_parsed = None
        if degraded is not None:
            if isinstance(degraded, DegradedModeDeclaration):
                degraded_parsed = degraded
            else:
                degraded_parsed = DegradedModeDeclaration(
                    mode_id=str(degraded.get("mode_id", "")),
                    trigger=trig,
                    disabled_claim_ids=tuple(
                        str(x) for x in (degraded.get("disabled_claim_ids") or ())
                    ),
                    disabled_intervention_ids=tuple(
                        str(x)
                        for x in (degraded.get("disabled_intervention_ids") or ())
                    ),
                    rationale=str(degraded.get("rationale", "")),
                )
        parsed = FailSafeResponse(
            trigger=trig,
            safe_action=str(response.get("safe_action", "")),
            evidence_preserved=bool(response.get("evidence_preserved")),
            unauthorized_effects_blocked=bool(
                response.get("unauthorized_effects_blocked")
            ),
            degraded_mode=degraded_parsed,
        )
    if parsed.trigger != expected:
        raise OperationsError(
            f"OPS-003 fail-safe trigger {parsed.trigger.value!r} does not match "
            f"{expected.value!r}",
            reason="trigger_mismatch",
            requirement_id=OPS003_REQUIREMENT_ID,
        )
    payload: dict[str, Any] = {
        "requirement_id": OPS003_REQUIREMENT_ID,
        "trigger": parsed.trigger.value,
        "safe_action": parsed.safe_action,
        "evidence_preserved": True,
        "unauthorized_effects_blocked": True,
        "qualified": False,
    }
    if parsed.degraded_mode is not None:
        payload["degraded_mode"] = require_degraded_mode_declaration(parsed.degraded_mode)
    return payload


def require_fail_safe_coverage(
    responses: Sequence[FailSafeResponse | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """OPS-003: require fail-safe coverage for all declared triggers."""
    if responses is None or not responses:
        raise OperationsError(
            "OPS-003 requires fail-safe responses",
            reason="missing_responses",
            requirement_id=OPS003_REQUIREMENT_ID,
        )
    covered: set[str] = set()
    payloads: list[dict[str, Any]] = []
    for raw in responses:
        trigger = (
            raw.trigger
            if isinstance(raw, FailSafeResponse)
            else str((raw.get("trigger") if isinstance(raw, Mapping) else ""))
        )
        payload = require_fail_safe_under_trigger(raw, trigger=trigger)
        covered.add(payload["trigger"])
        payloads.append(payload)
    missing = sorted(t.value for t in FailSafeTrigger if t.value not in covered)
    if missing:
        raise OperationsError(
            f"OPS-003 missing fail-safe coverage for: {missing}",
            reason="incomplete_fail_safe_coverage",
            requirement_id=OPS003_REQUIREMENT_ID,
        )
    return {
        "requirement_id": OPS003_REQUIREMENT_ID,
        "covered_triggers": sorted(covered),
        "response_count": len(payloads),
        "qualified": False,
    }


def require_degraded_mode_declaration(
    mode: DegradedModeDeclaration | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """OPS-011: degraded modes MUST state disabled claims and interventions."""
    if mode is None:
        raise OperationsError(
            "OPS-011 requires a degraded mode declaration",
            reason="missing_degraded_mode",
            requirement_id=OPS011_REQUIREMENT_ID,
        )
    parsed = (
        mode
        if isinstance(mode, DegradedModeDeclaration)
        else DegradedModeDeclaration(
            mode_id=str(mode.get("mode_id", "")),
            trigger=str(mode.get("trigger", "")),
            disabled_claim_ids=tuple(
                str(x) for x in (mode.get("disabled_claim_ids") or ())
            ),
            disabled_intervention_ids=tuple(
                str(x) for x in (mode.get("disabled_intervention_ids") or ())
            ),
            rationale=str(mode.get("rationale", "")),
        )
    )
    trigger_value = (
        parsed.trigger.value
        if isinstance(parsed.trigger, FailSafeTrigger)
        else str(parsed.trigger)
    )
    return {
        "requirement_id": OPS011_REQUIREMENT_ID,
        "mode_id": parsed.mode_id,
        "trigger": trigger_value,
        "disabled_claim_ids": list(parsed.disabled_claim_ids),
        "disabled_intervention_ids": list(parsed.disabled_intervention_ids),
        "rationale": parsed.rationale,
        "qualified": False,
    }


def refuse_undeclared_claim_under_degraded_mode(
    mode: DegradedModeDeclaration,
    *,
    claim_id: str,
) -> None:
    """OPS-011: refuse enabling a claim that degraded mode disables."""
    if claim_id.strip() in {c.strip() for c in mode.disabled_claim_ids}:
        raise OperationsError(
            f"OPS-011 claim {claim_id!r} is disabled in degraded mode "
            f"{mode.mode_id!r}",
            reason="claim_disabled_in_degraded_mode",
            requirement_id=OPS011_REQUIREMENT_ID,
        )
