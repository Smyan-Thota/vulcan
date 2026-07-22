"""Sandbox boundary observer attachment for isolated runs (EVD-006).

When isolation is registered, attach a ``SandboxBoundaryObserver`` so side
effects are observable at the sandbox boundary — not solely via worker claims.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.sandbox_effects import (
    EVD006_REQUIREMENT_ID,
    SANDBOX_SIDE_EFFECT_EVENT,
    BoundaryVsWorkerReport,
    SandboxBoundaryObserver,
    SandboxEffectError,
    SideEffectCategory,
    SideEffectObservation,
)
from vulcan_continuum.runtime.isolation import RunIsolationRegistration

SANDBOX_BOUNDARY_ATTACHED_EVENT = "isolation.sandbox.boundary_attached"
SANDBOX_BOUNDARY_COMPARE_EVENT = "sandbox.boundary_vs_worker"


class SandboxBoundaryRuntimeError(ValueError):
    """Raised when sandbox boundary runtime wiring fails closed."""


@dataclass(frozen=True)
class SandboxIsolationContext:
    """Isolation registration with an attached boundary observer (EVD-006)."""

    registration: RunIsolationRegistration
    boundary_observer: SandboxBoundaryObserver

    @property
    def sandbox_id(self) -> str:
        return self.boundary_observer.sandbox_id

    @property
    def active(self) -> bool:
        """True when isolation tier implies a sandbox boundary is in play."""
        return self.registration.isolation_tier is not None


def attach_sandbox_boundary_observer(
    registration: RunIsolationRegistration,
) -> SandboxIsolationContext:
    """Attach a boundary observer when run isolation is registered (EVD-006)."""
    observer = SandboxBoundaryObserver(sandbox_id=registration.run_id)
    return SandboxIsolationContext(
        registration=registration,
        boundary_observer=observer,
    )


def boundary_attachment_payload(context: SandboxIsolationContext) -> dict[str, Any]:
    """Payload for isolation.sandbox.boundary_attached evidence."""
    counts = context.boundary_observer.stub_observe_all_categories_empty()
    return {
        "sandbox_id": context.sandbox_id,
        "trial_id": context.registration.trial_id,
        "run_id": context.registration.run_id,
        "isolation_tier": context.registration.isolation_tier.value,
        "risk_profile": context.registration.risk_profile.value,
        "boundary_category_counts": counts,
        "worker_self_report_not_sufficient": True,
        "requirement_id": EVD006_REQUIREMENT_ID,
    }


def comparison_event_payload(report: BoundaryVsWorkerReport) -> dict[str, Any]:
    """Serialize a boundary-vs-worker comparison for evidence emission."""
    return {
        "category": report.category.value,
        "boundary_count": report.boundary_count,
        "worker_claim_count": report.worker_claim_count,
        "boundary_only_ids": list(report.boundary_only_ids),
        "worker_only_ids": list(report.worker_only_ids),
        "agreed_ids": list(report.agreed_ids),
        "sole_reliance_on_worker": report.sole_reliance_on_worker,
        "audit": list(report.audit),
        "requirement_id": EVD006_REQUIREMENT_ID,
    }


def observation_event_payload(observation: SideEffectObservation) -> dict[str, Any]:
    """Serialize one side-effect observation for evidence emission."""
    return {
        "category": observation.category.value,
        "source": observation.source.value,
        "effect_id": observation.effect_id,
        "summary": observation.summary,
        "observed_at": observation.observed_at.isoformat().replace("+00:00", "Z"),
        "details": dict(observation.details),
        "requirement_id": EVD006_REQUIREMENT_ID,
    }


def emit_boundary_attachment_event(
    *,
    trial_id: str,
    run_id: str,
    trace_id: str,
    actor: str,
    context: SandboxIsolationContext,
    monotonic_seq: int,
    provenance: dict[str, Any] | None = None,
) -> EventEnvelope:
    """Emit evidence that a sandbox boundary observer was attached."""
    payload = boundary_attachment_payload(context)
    return EventEnvelope.create(
        trial_id=trial_id,
        run_id=run_id,
        trace_id=trace_id,
        actor=actor,
        event_type=SANDBOX_BOUNDARY_ATTACHED_EVENT,
        monotonic_seq=monotonic_seq,
        provenance=provenance,
        payload=payload,
    )


def emit_side_effect_observed_event(
    *,
    trial_id: str,
    run_id: str,
    trace_id: str,
    actor: str,
    observation: SideEffectObservation,
    monotonic_seq: int,
    provenance: dict[str, Any] | None = None,
) -> EventEnvelope:
    """Emit one sandbox side-effect observation into evidence."""
    return EventEnvelope.create(
        trial_id=trial_id,
        run_id=run_id,
        trace_id=trace_id,
        actor=actor,
        event_type=SANDBOX_SIDE_EFFECT_EVENT,
        monotonic_seq=monotonic_seq,
        provenance=provenance,
        payload=observation_event_payload(observation),
    )


def emit_boundary_vs_worker_event(
    *,
    trial_id: str,
    run_id: str,
    trace_id: str,
    actor: str,
    report: BoundaryVsWorkerReport,
    monotonic_seq: int,
    provenance: dict[str, Any] | None = None,
) -> EventEnvelope:
    """Emit boundary-vs-worker comparison into evidence (EVD-006)."""
    return EventEnvelope.create(
        trial_id=trial_id,
        run_id=run_id,
        trace_id=trace_id,
        actor=actor,
        event_type=SANDBOX_BOUNDARY_COMPARE_EVENT,
        monotonic_seq=monotonic_seq,
        provenance=provenance,
        payload=comparison_event_payload(report),
    )


def assert_boundary_not_worker_only(
    context: SandboxIsolationContext,
    category: SideEffectCategory,
) -> tuple[SideEffectObservation, ...]:
    """Fail closed when only worker self-reports exist for a category."""
    try:
        return context.boundary_observer.require_boundary_evidence(category)
    except SandboxEffectError as exc:
        raise SandboxBoundaryRuntimeError(str(exc)) from exc
