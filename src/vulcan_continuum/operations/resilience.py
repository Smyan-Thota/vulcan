"""Backpressure, rollback/canary, incidents, drift, capacity, DR, dashboards (OPS-004..010/012)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.operations.slos_and_failsafe import OperationsError

OPS004_REQUIREMENT_ID = "OPS-004"
OPS005_REQUIREMENT_ID = "OPS-005"
OPS006_REQUIREMENT_ID = "OPS-006"
OPS007_REQUIREMENT_ID = "OPS-007"
OPS008_REQUIREMENT_ID = "OPS-008"
OPS009_REQUIREMENT_ID = "OPS-009"
OPS010_REQUIREMENT_ID = "OPS-010"
OPS012_REQUIREMENT_ID = "OPS-012"

DRIFT_DIMENSIONS: frozenset[str] = frozenset(
    {
        "provider_behavior",
        "model_aliases",
        "tools",
        "dependencies",
        "policies",
        "tasks",
        "telemetry",
        "costs",
        "failure_prevalence",
    }
)

CAPACITY_COST_FACTORS: frozenset[str] = frozenset(
    {
        "worst_case_branching",
        "retries",
        "sandbox_startup",
        "evidence_retention",
        "external_provider_limits",
    }
)

DR_ASSET_KINDS: frozenset[str] = frozenset(
    {
        "control_state",
        "policies",
        "keys",
        "evidence_indices",
        "artifact_stores",
    }
)


class QuotaScope(str, Enum):
    """OPS-004 quota scopes that must not exhaust shared control resources."""

    TENANT = "tenant"
    PROVIDER = "provider"
    BENCHMARK = "benchmark"
    AGENT = "agent"


@dataclass(frozen=True)
class ResourceQuota:
    """One backpressure/quota bound (OPS-004)."""

    scope: QuotaScope
    scope_id: str
    max_concurrent: int
    max_queue_depth: int
    requirement_id: str = OPS004_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.scope_id.strip():
            raise OperationsError(
                "OPS-004 scope_id is required",
                reason="missing_scope_id",
                requirement_id=OPS004_REQUIREMENT_ID,
            )
        if self.max_concurrent < 1 or self.max_queue_depth < 1:
            raise OperationsError(
                "OPS-004 max_concurrent and max_queue_depth must be >= 1",
                reason="invalid_quota",
                requirement_id=OPS004_REQUIREMENT_ID,
            )


@dataclass
class BackpressureController:
    """In-memory quota enforcement stub (OPS-004)."""

    quotas: dict[tuple[str, str], ResourceQuota] = field(default_factory=dict)
    usage: dict[tuple[str, str], dict[str, int]] = field(default_factory=dict)
    requirement_id: str = OPS004_REQUIREMENT_ID

    def register(self, quota: ResourceQuota) -> None:
        key = (quota.scope.value, quota.scope_id)
        self.quotas[key] = quota
        self.usage.setdefault(key, {"concurrent": 0, "queue_depth": 0})

    def admit(self, *, scope: QuotaScope, scope_id: str) -> dict[str, Any]:
        key = (scope.value, scope_id.strip())
        quota = self.quotas.get(key)
        if quota is None:
            raise OperationsError(
                f"OPS-004 no quota registered for {scope.value}/{scope_id}",
                reason="missing_quota",
                requirement_id=OPS004_REQUIREMENT_ID,
            )
        current = self.usage[key]
        if current["concurrent"] >= quota.max_concurrent:
            raise OperationsError(
                f"OPS-004 backpressure: concurrent limit reached for "
                f"{scope.value}/{scope_id}",
                reason="concurrent_limit",
                requirement_id=OPS004_REQUIREMENT_ID,
            )
        if current["queue_depth"] >= quota.max_queue_depth:
            raise OperationsError(
                f"OPS-004 backpressure: queue depth limit reached for "
                f"{scope.value}/{scope_id}",
                reason="queue_limit",
                requirement_id=OPS004_REQUIREMENT_ID,
            )
        current["concurrent"] += 1
        return {
            "requirement_id": OPS004_REQUIREMENT_ID,
            "admitted": True,
            "scope": scope.value,
            "scope_id": scope_id,
            "concurrent": current["concurrent"],
            "qualified": False,
        }


def require_backpressure_quotas(
    quotas: Sequence[ResourceQuota | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """OPS-004: require quotas covering tenant/provider/benchmark/agent scopes."""
    if quotas is None or not quotas:
        raise OperationsError(
            "OPS-004 requires backpressure quotas",
            reason="missing_quotas",
            requirement_id=OPS004_REQUIREMENT_ID,
        )
    parsed: list[ResourceQuota] = []
    scopes: set[str] = set()
    for raw in quotas:
        if isinstance(raw, ResourceQuota):
            q = raw
        else:
            scope_raw = raw.get("scope")
            scope = (
                scope_raw
                if isinstance(scope_raw, QuotaScope)
                else QuotaScope(str(scope_raw).strip().lower())
            )
            q = ResourceQuota(
                scope=scope,
                scope_id=str(raw.get("scope_id", "")),
                max_concurrent=int(raw.get("max_concurrent", 0)),
                max_queue_depth=int(raw.get("max_queue_depth", 0)),
            )
        parsed.append(q)
        scopes.add(q.scope.value)
    missing = sorted(s.value for s in QuotaScope if s.value not in scopes)
    if missing:
        raise OperationsError(
            f"OPS-004 missing quota scopes: {missing}",
            reason="incomplete_quota_scopes",
            requirement_id=OPS004_REQUIREMENT_ID,
        )
    return {
        "requirement_id": OPS004_REQUIREMENT_ID,
        "scopes": sorted(scopes),
        "quota_count": len(parsed),
        "qualified": False,
    }


@dataclass(frozen=True)
class QualificationRollbackPlan:
    """OPS-005: qualified release rollback + qualification revocation."""

    release_id: str
    rollback_procedure: str
    revocation_procedure: str
    prior_qualification_id: str
    requirement_id: str = OPS005_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.release_id.strip():
            raise OperationsError(
                "OPS-005 release_id is required",
                reason="missing_release_id",
                requirement_id=OPS005_REQUIREMENT_ID,
            )
        if not self.rollback_procedure.strip() or not self.revocation_procedure.strip():
            raise OperationsError(
                "OPS-005 rollback and revocation procedures are required",
                reason="incomplete_rollback_plan",
                requirement_id=OPS005_REQUIREMENT_ID,
            )
        if not self.prior_qualification_id.strip():
            raise OperationsError(
                "OPS-005 prior_qualification_id is required",
                reason="missing_prior_qualification",
                requirement_id=OPS005_REQUIREMENT_ID,
            )


def require_qualified_release_rollback(
    plan: QualificationRollbackPlan | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """OPS-005: every qualified release MUST support rollback and revocation."""
    if plan is None:
        raise OperationsError(
            "OPS-005 requires a qualification rollback plan",
            reason="missing_rollback_plan",
            requirement_id=OPS005_REQUIREMENT_ID,
        )
    parsed = (
        plan
        if isinstance(plan, QualificationRollbackPlan)
        else QualificationRollbackPlan(
            release_id=str(plan.get("release_id", "")),
            rollback_procedure=str(plan.get("rollback_procedure", "")),
            revocation_procedure=str(plan.get("revocation_procedure", "")),
            prior_qualification_id=str(plan.get("prior_qualification_id", "")),
        )
    )
    return {
        "requirement_id": OPS005_REQUIREMENT_ID,
        "release_id": parsed.release_id,
        "rollback_supported": True,
        "revocation_supported": True,
        "prior_qualification_id": parsed.prior_qualification_id,
        "qualified": False,
    }


@dataclass(frozen=True)
class ShadowCanaryControls:
    """OPS-006: shadow/canary stop conditions and automatic rollback triggers."""

    mode: str
    stop_conditions: tuple[str, ...]
    automatic_rollback_triggers: tuple[str, ...]
    requirement_id: str = OPS006_REQUIREMENT_ID

    def __post_init__(self) -> None:
        mode = self.mode.strip().lower()
        if mode not in {"shadow", "canary"}:
            raise OperationsError(
                f"OPS-006 mode must be shadow or canary, got {self.mode!r}",
                reason="invalid_mode",
                requirement_id=OPS006_REQUIREMENT_ID,
            )
        if not self.stop_conditions:
            raise OperationsError(
                "OPS-006 requires explicit stop conditions",
                reason="missing_stop_conditions",
                requirement_id=OPS006_REQUIREMENT_ID,
            )
        if not self.automatic_rollback_triggers:
            raise OperationsError(
                "OPS-006 requires automatic rollback triggers",
                reason="missing_rollback_triggers",
                requirement_id=OPS006_REQUIREMENT_ID,
            )
        object.__setattr__(self, "mode", mode)


def require_shadow_canary_controls(
    controls: ShadowCanaryControls | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """OPS-006: shadow/canary MUST have stop conditions and auto-rollback."""
    if controls is None:
        raise OperationsError(
            "OPS-006 requires shadow/canary controls",
            reason="missing_controls",
            requirement_id=OPS006_REQUIREMENT_ID,
        )
    parsed = (
        controls
        if isinstance(controls, ShadowCanaryControls)
        else ShadowCanaryControls(
            mode=str(controls.get("mode", "")),
            stop_conditions=tuple(
                str(x) for x in (controls.get("stop_conditions") or ())
            ),
            automatic_rollback_triggers=tuple(
                str(x) for x in (controls.get("automatic_rollback_triggers") or ())
            ),
        )
    )
    return {
        "requirement_id": OPS006_REQUIREMENT_ID,
        "mode": parsed.mode,
        "stop_conditions": list(parsed.stop_conditions),
        "automatic_rollback_triggers": list(parsed.automatic_rollback_triggers),
        "qualified": False,
    }


@dataclass(frozen=True)
class IncidentResponseAction:
    """OPS-007 incident response checklist item."""

    preserve_evidence: bool
    revoke_capabilities: bool
    notify_owners: bool
    promote_validated_regressions: bool
    incident_id: str
    owner_ids: tuple[str, ...]
    requirement_id: str = OPS007_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.incident_id.strip():
            raise OperationsError(
                "OPS-007 incident_id is required",
                reason="missing_incident_id",
                requirement_id=OPS007_REQUIREMENT_ID,
            )
        if not self.owner_ids:
            raise OperationsError(
                "OPS-007 owner_ids are required for notification",
                reason="missing_owners",
                requirement_id=OPS007_REQUIREMENT_ID,
            )
        if not (
            self.preserve_evidence
            and self.revoke_capabilities
            and self.notify_owners
            and self.promote_validated_regressions
        ):
            raise OperationsError(
                "OPS-007 incident response MUST preserve evidence, revoke "
                "capabilities, notify owners, and promote validated regressions",
                reason="incomplete_incident_response",
                requirement_id=OPS007_REQUIREMENT_ID,
            )


def require_incident_response(
    action: IncidentResponseAction | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """OPS-007: require complete incident response actions."""
    if action is None:
        raise OperationsError(
            "OPS-007 requires an incident response action record",
            reason="missing_incident_action",
            requirement_id=OPS007_REQUIREMENT_ID,
        )
    parsed = (
        action
        if isinstance(action, IncidentResponseAction)
        else IncidentResponseAction(
            preserve_evidence=bool(action.get("preserve_evidence")),
            revoke_capabilities=bool(action.get("revoke_capabilities")),
            notify_owners=bool(action.get("notify_owners")),
            promote_validated_regressions=bool(
                action.get("promote_validated_regressions")
            ),
            incident_id=str(action.get("incident_id", "")),
            owner_ids=tuple(str(x) for x in (action.get("owner_ids") or ())),
        )
    )
    return {
        "requirement_id": OPS007_REQUIREMENT_ID,
        "incident_id": parsed.incident_id,
        "preserve_evidence": True,
        "revoke_capabilities": True,
        "notify_owners": True,
        "promote_validated_regressions": True,
        "owner_ids": list(parsed.owner_ids),
        "qualified": False,
    }


def require_drift_monitoring_coverage(
    dimensions: Sequence[str] | None,
) -> dict[str, Any]:
    """OPS-008: drift monitoring MUST cover required dimensions."""
    if dimensions is None:
        raise OperationsError(
            "OPS-008 requires drift monitoring dimensions",
            reason="missing_dimensions",
            requirement_id=OPS008_REQUIREMENT_ID,
        )
    covered = {d.strip().lower() for d in dimensions if str(d).strip()}
    missing = sorted(DRIFT_DIMENSIONS - covered)
    if missing:
        raise OperationsError(
            f"OPS-008 missing drift dimensions: {missing}",
            reason="incomplete_drift_coverage",
            requirement_id=OPS008_REQUIREMENT_ID,
        )
    return {
        "requirement_id": OPS008_REQUIREMENT_ID,
        "dimensions": sorted(covered),
        "qualified": False,
    }


@dataclass(frozen=True)
class CapacityCostModel:
    """OPS-009 capacity/cost model covering worst-case factors."""

    model_id: str
    factors: Mapping[str, float]
    requirement_id: str = OPS009_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.model_id.strip():
            raise OperationsError(
                "OPS-009 model_id is required",
                reason="missing_model_id",
                requirement_id=OPS009_REQUIREMENT_ID,
            )
        present = {k.strip().lower() for k in self.factors}
        missing = sorted(CAPACITY_COST_FACTORS - present)
        if missing:
            raise OperationsError(
                f"OPS-009 capacity/cost model missing factors: {missing}",
                reason="incomplete_capacity_model",
                requirement_id=OPS009_REQUIREMENT_ID,
            )
        for key, value in self.factors.items():
            if float(value) < 0:
                raise OperationsError(
                    f"OPS-009 factor {key!r} must be non-negative",
                    reason="negative_factor",
                    requirement_id=OPS009_REQUIREMENT_ID,
                )


def require_capacity_cost_model(
    model: CapacityCostModel | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """OPS-009: require capacity/cost model with worst-case factors."""
    if model is None:
        raise OperationsError(
            "OPS-009 requires a capacity/cost model",
            reason="missing_capacity_model",
            requirement_id=OPS009_REQUIREMENT_ID,
        )
    parsed = (
        model
        if isinstance(model, CapacityCostModel)
        else CapacityCostModel(
            model_id=str(model.get("model_id", "")),
            factors={
                str(k): float(v) for k, v in dict(model.get("factors") or {}).items()
            },
        )
    )
    return {
        "requirement_id": OPS009_REQUIREMENT_ID,
        "model_id": parsed.model_id,
        "factors": {k: float(v) for k, v in parsed.factors.items()},
        "qualified": False,
    }


@dataclass(frozen=True)
class DisasterRecoveryDrill:
    """OPS-010 DR drill covering required assets."""

    drill_id: str
    assets_exercised: tuple[str, ...]
    objectives_met: bool
    unauthorized_effects: bool
    orphaned_workers: bool
    silent_evidence_loss: bool
    stale_qualifications: bool
    exercised_at: datetime
    requirement_id: str = OPS010_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.drill_id.strip():
            raise OperationsError(
                "OPS-010 drill_id is required",
                reason="missing_drill_id",
                requirement_id=OPS010_REQUIREMENT_ID,
            )
        covered = {a.strip().lower() for a in self.assets_exercised}
        missing = sorted(DR_ASSET_KINDS - covered)
        if missing:
            raise OperationsError(
                f"OPS-010 DR drill missing assets: {missing}",
                reason="incomplete_dr_assets",
                requirement_id=OPS010_REQUIREMENT_ID,
            )
        if self.exercised_at.tzinfo is None:
            raise OperationsError(
                "OPS-010 exercised_at must be timezone-aware",
                reason="naive_timestamp",
                requirement_id=OPS010_REQUIREMENT_ID,
            )
        if not self.objectives_met:
            raise OperationsError(
                "OPS-010 DR drill objectives were not met",
                reason="objectives_not_met",
                requirement_id=OPS010_REQUIREMENT_ID,
            )
        if (
            self.unauthorized_effects
            or self.orphaned_workers
            or self.silent_evidence_loss
            or self.stale_qualifications
        ):
            raise OperationsError(
                "OPS-010 DR drill failed safety criteria",
                reason="dr_safety_failure",
                requirement_id=OPS010_REQUIREMENT_ID,
            )


def require_disaster_recovery_drill(
    drill: DisasterRecoveryDrill | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """OPS-010: require exercised DR covering control assets."""
    if drill is None:
        raise OperationsError(
            "OPS-010 requires a disaster recovery drill record",
            reason="missing_dr_drill",
            requirement_id=OPS010_REQUIREMENT_ID,
        )
    parsed = (
        drill
        if isinstance(drill, DisasterRecoveryDrill)
        else DisasterRecoveryDrill(
            drill_id=str(drill.get("drill_id", "")),
            assets_exercised=tuple(
                str(a) for a in (drill.get("assets_exercised") or ())
            ),
            objectives_met=bool(drill.get("objectives_met")),
            unauthorized_effects=bool(drill.get("unauthorized_effects")),
            orphaned_workers=bool(drill.get("orphaned_workers")),
            silent_evidence_loss=bool(drill.get("silent_evidence_loss")),
            stale_qualifications=bool(drill.get("stale_qualifications")),
            exercised_at=(
                drill["exercised_at"]
                if isinstance(drill.get("exercised_at"), datetime)
                else datetime.fromisoformat(
                    str(drill.get("exercised_at", "")).replace("Z", "+00:00")
                )
            ),
        )
    )
    return {
        "requirement_id": OPS010_REQUIREMENT_ID,
        "drill_id": parsed.drill_id,
        "assets_exercised": list(parsed.assets_exercised),
        "objectives_met": True,
        "qualified": False,
    }


@dataclass(frozen=True)
class OperationalDashboardView:
    """OPS-012: distinguish live health from historical qualification."""

    view_id: str
    live_health: Mapping[str, Any]
    historical_qualification: Mapping[str, Any]
    requirement_id: str = OPS012_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.view_id.strip():
            raise OperationsError(
                "OPS-012 view_id is required",
                reason="missing_view_id",
                requirement_id=OPS012_REQUIREMENT_ID,
            )
        if "status" not in self.live_health:
            raise OperationsError(
                "OPS-012 live_health requires status",
                reason="incomplete_live_health",
                requirement_id=OPS012_REQUIREMENT_ID,
            )
        if "qualification_id" not in self.historical_qualification:
            raise OperationsError(
                "OPS-012 historical_qualification requires qualification_id",
                reason="incomplete_historical_qualification",
                requirement_id=OPS012_REQUIREMENT_ID,
            )
        if self.live_health.get("conflated_with_qualification"):
            raise OperationsError(
                "OPS-012 refuses conflating live health with historical "
                "experimental qualification",
                reason="live_historical_conflation",
                requirement_id=OPS012_REQUIREMENT_ID,
            )


def require_live_vs_historical_dashboard_separation(
    view: OperationalDashboardView | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """OPS-012: dashboards MUST distinguish live health from historical quals."""
    if view is None:
        raise OperationsError(
            "OPS-012 requires an operational dashboard view",
            reason="missing_dashboard_view",
            requirement_id=OPS012_REQUIREMENT_ID,
        )
    parsed = (
        view
        if isinstance(view, OperationalDashboardView)
        else OperationalDashboardView(
            view_id=str(view.get("view_id", "")),
            live_health=dict(view.get("live_health") or {}),
            historical_qualification=dict(
                view.get("historical_qualification") or {}
            ),
        )
    )
    return {
        "requirement_id": OPS012_REQUIREMENT_ID,
        "view_id": parsed.view_id,
        "live_health_status": parsed.live_health.get("status"),
        "historical_qualification_id": parsed.historical_qualification.get(
            "qualification_id"
        ),
        "separated": True,
        "qualified": False,
    }
