"""Sandbox-boundary side-effect observation stubs (EVD-006).

Process, filesystem, network, environment, package, test, and policy side
effects MUST be observable at the sandbox boundary — not solely via worker
self-report. The observer API is distinct from worker claims.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

EVD006_REQUIREMENT_ID = "EVD-006"

SANDBOX_SIDE_EFFECT_EVENT = "sandbox.side_effect.observed"


class SideEffectCategory(str, Enum):
    """Categories of side effects observable at the sandbox boundary."""

    PROCESS = "process"
    FILESYSTEM = "filesystem"
    NETWORK = "network"
    ENVIRONMENT = "environment"
    PACKAGE = "package"
    TEST = "test"
    POLICY = "policy"


class ObservationSource(str, Enum):
    """Who produced the observation — boundary observer vs worker claim."""

    SANDBOX_BOUNDARY = "sandbox_boundary"
    WORKER_SELF_REPORT = "worker_self_report"


class SandboxEffectError(ValueError):
    """Raised when sandbox-boundary observation invariants fail (fail closed)."""


class SideEffectObservation(BaseModel):
    """One side-effect observation with explicit source attribution (EVD-006)."""

    category: SideEffectCategory
    source: ObservationSource
    effect_id: str
    summary: str
    observed_at: datetime
    details: dict[str, Any] = Field(default_factory=dict)
    requirement_id: str = EVD006_REQUIREMENT_ID

    @property
    def is_boundary_observation(self) -> bool:
        return self.source is ObservationSource.SANDBOX_BOUNDARY

    @property
    def is_worker_claim(self) -> bool:
        return self.source is ObservationSource.WORKER_SELF_REPORT


class BoundaryVsWorkerReport(BaseModel):
    """Compare boundary observations against worker self-reports (EVD-006)."""

    category: SideEffectCategory
    boundary_count: int
    worker_claim_count: int
    boundary_only_ids: list[str] = Field(default_factory=list)
    worker_only_ids: list[str] = Field(default_factory=list)
    agreed_ids: list[str] = Field(default_factory=list)
    sole_reliance_on_worker: bool
    audit: list[str] = Field(default_factory=list)


@dataclass
class SandboxBoundaryObserver:
    """Observe side effects at the sandbox boundary (EVD-006).

    Worker self-reports may be recorded for comparison, but they are never
    treated as authoritative boundary evidence. Qualification paths that rely
    solely on worker claims must fail closed.
    """

    sandbox_id: str
    _boundary: list[SideEffectObservation] = field(default_factory=list)
    _worker_claims: list[SideEffectObservation] = field(default_factory=list)

    def observe_boundary(
        self,
        *,
        category: SideEffectCategory,
        effect_id: str,
        summary: str,
        details: dict[str, Any] | None = None,
    ) -> SideEffectObservation:
        """Record an observer-side measurement at the sandbox boundary."""
        effect = effect_id.strip()
        if not effect:
            raise SandboxEffectError("effect_id is required for boundary observation")
        obs = SideEffectObservation(
            category=category,
            source=ObservationSource.SANDBOX_BOUNDARY,
            effect_id=effect,
            summary=summary.strip() or category.value,
            observed_at=datetime.now(timezone.utc),
            details=dict(details or {}),
        )
        self._boundary.append(obs)
        return obs

    def record_worker_claim(
        self,
        *,
        category: SideEffectCategory,
        effect_id: str,
        summary: str,
        details: dict[str, Any] | None = None,
    ) -> SideEffectObservation:
        """Record a worker self-report — NOT authoritative for EVD-006."""
        effect = effect_id.strip()
        if not effect:
            raise SandboxEffectError("effect_id is required for worker claim")
        obs = SideEffectObservation(
            category=category,
            source=ObservationSource.WORKER_SELF_REPORT,
            effect_id=effect,
            summary=summary.strip() or category.value,
            observed_at=datetime.now(timezone.utc),
            details=dict(details or {}),
        )
        self._worker_claims.append(obs)
        return obs

    def boundary_observations(
        self, category: SideEffectCategory | None = None
    ) -> tuple[SideEffectObservation, ...]:
        if category is None:
            return tuple(self._boundary)
        return tuple(o for o in self._boundary if o.category is category)

    def worker_claims(
        self, category: SideEffectCategory | None = None
    ) -> tuple[SideEffectObservation, ...]:
        if category is None:
            return tuple(self._worker_claims)
        return tuple(o for o in self._worker_claims if o.category is category)

    def compare(self, category: SideEffectCategory) -> BoundaryVsWorkerReport:
        """Diff boundary observations vs worker claims for one category."""
        boundary_ids = {o.effect_id for o in self.boundary_observations(category)}
        worker_ids = {o.effect_id for o in self.worker_claims(category)}
        agreed = sorted(boundary_ids & worker_ids)
        boundary_only = sorted(boundary_ids - worker_ids)
        worker_only = sorted(worker_ids - boundary_ids)
        sole_worker = bool(worker_ids) and not boundary_ids
        audit = [
            f"evd006_compare_{category.value}",
            "boundary_authoritative",
            "worker_self_report_not_sufficient",
        ]
        if sole_worker:
            audit.append("evd006_sole_worker_reliance")
        return BoundaryVsWorkerReport(
            category=category,
            boundary_count=len(boundary_ids),
            worker_claim_count=len(worker_ids),
            boundary_only_ids=boundary_only,
            worker_only_ids=worker_only,
            agreed_ids=agreed,
            sole_reliance_on_worker=sole_worker,
            audit=audit,
        )

    def require_boundary_evidence(
        self, category: SideEffectCategory
    ) -> tuple[SideEffectObservation, ...]:
        """Fail closed: refuse to treat worker-only claims as EVD-006 evidence."""
        boundary = self.boundary_observations(category)
        if boundary:
            return boundary
        report = self.compare(category)
        if report.sole_reliance_on_worker:
            raise SandboxEffectError(
                f"EVD-006 refuses sole reliance on worker self-report for "
                f"category={category.value!r}; sandbox-boundary observation required"
            )
        raise SandboxEffectError(
            f"no sandbox-boundary observations for category={category.value!r} "
            f"(EVD-006)"
        )

    def stub_observe_all_categories_empty(self) -> dict[str, int]:
        """Deep stub: declare every required category with zero boundary hits.

        Useful for fail-closed harness wiring before real observers attach.
        Does not invent side effects.
        """
        return {c.value: len(self.boundary_observations(c)) for c in SideEffectCategory}
