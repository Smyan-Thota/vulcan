"""Claim registry governance wiring (CLM-005/006/008/009).

Integrates dependency invalidation, trial visibility, emergency exceptions,
and append-only public corrections across experiment and report surfaces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from vulcan_continuum.claim_corrections import (
    CLM009_REQUIREMENT_ID,
    AppendOnlyCorrectionLog,
    ClaimCorrectionError,
    CorrectionKind,
    append_public_correction,
    require_append_only_corrections,
)
from vulcan_continuum.claim_dependencies import (
    CLM005_REQUIREMENT_ID,
    ClaimDependencyError,
    DependencyChangeDisposition,
    apply_material_dependency_change,
    material_dependency_diff,
    refuse_new_results_under_stale_claim,
    require_dependency_change_handled,
)
from vulcan_continuum.claims import Claim, ClaimRegistry, ClaimStatus
from vulcan_continuum.emergency_exceptions import (
    CLM008_REQUIREMENT_ID,
    ClaimStrength,
    EmergencyException,
    EmergencyExceptionError,
    EmergencyExceptionRegistry,
    require_emergency_exception_bounds,
)
from vulcan_continuum.trial_visibility import (
    CLM006_REQUIREMENT_ID,
    VisibleTrialRecord,
    require_visible_non_success_trials,
)
from vulcan_continuum.qualification.readiness import finalize_unqualified_emit_production

_STRENGTH_ORDER: dict[ClaimStrength, int] = {
    ClaimStrength.ANECDOTE: 0,
    ClaimStrength.EXPLORATORY: 1,
    ClaimStrength.OPERATIONAL: 2,
    ClaimStrength.QUALIFIED_RELEASE: 3,
}


class ClaimGovernanceError(ValueError):
    """Raised when claim governance invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


def _claim_key(claim_id: str, version: str) -> str:
    return f"{claim_id}@{version}"


@dataclass
class ClaimGovernanceState:
    """Mutable governance context shared by registry, experiment, and reports."""

    registry: ClaimRegistry
    correction_log: AppendOnlyCorrectionLog = field(
        default_factory=AppendOnlyCorrectionLog
    )
    emergency_registry: EmergencyExceptionRegistry = field(
        default_factory=EmergencyExceptionRegistry
    )
    dependency_snapshots: dict[str, dict[str, str]] = field(default_factory=dict)
    correction_record_seq: int = field(default=0, repr=False)

    def register_dependency_snapshot(
        self,
        *,
        claim_id: str,
        version: str,
        dependencies: Mapping[str, str],
    ) -> None:
        if not dependencies:
            raise ClaimGovernanceError(
                "CLM-005 dependency snapshot must be non-empty",
                reason="empty_dependencies",
                requirement_id=CLM005_REQUIREMENT_ID,
            )
        self.dependency_snapshots[_claim_key(claim_id, version)] = dict(dependencies)

    def get_dependency_snapshot(
        self,
        claim_id: str,
        version: str,
    ) -> dict[str, str] | None:
        return self.dependency_snapshots.get(_claim_key(claim_id, version))


@dataclass(frozen=True)
class MaterialDependencyChangeRequest:
    """CLM-005/009: material dependency change with public correction metadata."""

    claim_id: str
    claim_version: str
    before: dict[str, str]
    after: dict[str, str]
    disposition: DependencyChangeDisposition | str
    actor_id: str
    rationale: str
    replacement_claim_id: str | None = None
    replacement_claim_version: str | None = None
    recorded_at: datetime | None = None


def apply_governed_material_dependency_change(
    state: ClaimGovernanceState,
    request: MaterialDependencyChangeRequest,
) -> dict[str, Any]:
    """CLM-005 + CLM-009: invalidate claim and append linked public correction."""
    changed = material_dependency_diff(request.before, request.after)
    if not changed:
        raise ClaimDependencyError(
            "CLM-005 no material dependency change detected",
            reason="no_material_change",
        )
    updated = apply_material_dependency_change(
        state.registry,
        claim_id=request.claim_id,
        version=request.claim_version,
        before=request.before,
        after=request.after,
        disposition=request.disposition,
    )
    state.dependency_snapshots[_claim_key(request.claim_id, request.claim_version)] = (
        dict(request.after)
    )
    state.correction_record_seq += 1
    record_id = f"corr-{request.claim_id}-{state.correction_record_seq}"
    disp = (
        request.disposition
        if isinstance(request.disposition, DependencyChangeDisposition)
        else DependencyChangeDisposition(str(request.disposition).strip().lower())
    )
    if disp is DependencyChangeDisposition.REVOKED:
        kind = CorrectionKind.REVOCATION
        replacement_id = None
        replacement_version = None
    else:
        kind = CorrectionKind.CORRECTION
        replacement_id = request.replacement_claim_id or request.claim_id
        replacement_version = request.replacement_claim_version or request.claim_version
    correction_digest = append_public_correction(
        state.correction_log,
        record_id=record_id,
        kind=kind,
        superseded_claim_id=request.claim_id,
        superseded_claim_version=request.claim_version,
        actor_id=request.actor_id,
        rationale=request.rationale,
        replacement_claim_id=replacement_id,
        replacement_claim_version=replacement_version,
        recorded_at=request.recorded_at,
    )
    dependency_payload = require_dependency_change_handled(
        claim=updated,
        before=request.before,
        after=request.after,
    )
    return finalize_unqualified_emit_production(
        {
            "requirement_ids": [CLM005_REQUIREMENT_ID, CLM009_REQUIREMENT_ID],
            "claim_id": updated.claim_id,
            "claim_version": updated.version,
            "status": updated.status.value,
            "material_changes": sorted(changed),
            "correction_record_id": record_id,
            "correction_digest": correction_digest,
            "correction_chain_digest": state.correction_log.chain_digest(),
            "dependency": dependency_payload,
            "qualified": False,
        }
    )


def enforce_trial_visibility_for_aggregation(
    trials: Sequence[VisibleTrialRecord | Mapping[str, Any]] | None,
    *,
    claim: Claim | Mapping[str, Any] | None = None,
    displaying_new_results: bool = True,
) -> dict[str, Any]:
    """CLM-006 + CLM-005: visible non-success trials; refuse stale claim results."""
    visibility = require_visible_non_success_trials(trials)
    if claim is not None:
        refuse_new_results_under_stale_claim(
            claim=claim,
            displaying_new_results=displaying_new_results,
        )
    return finalize_unqualified_emit_production(
        {
            **visibility,
            "claim_checked": claim is not None,
            "qualified": False,
        }
    )


def consult_emergency_for_claim_strength(
    registry: EmergencyExceptionRegistry | None,
    *,
    requested_strength: ClaimStrength | str,
    exception_id: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """CLM-008: consult emergency exceptions before authorizing stronger claims."""
    clock = now or datetime.now(timezone.utc)
    strength = (
        requested_strength
        if isinstance(requested_strength, ClaimStrength)
        else ClaimStrength(str(requested_strength).strip().lower())
    )
    if _STRENGTH_ORDER[strength] <= _STRENGTH_ORDER[ClaimStrength.OPERATIONAL]:
        return finalize_unqualified_emit_production(
            {
                "requirement_id": CLM008_REQUIREMENT_ID,
                "requested_strength": strength.value,
                "exception_required": False,
                "authorized": True,
                "qualified": False,
            }
        )
    if registry is None or not registry.exceptions:
        raise EmergencyExceptionError(
            f"CLM-008 refuses {strength.value} claim without emergency exception registry",
            reason="missing_exception_registry",
        )
    if exception_id is None:
        raise EmergencyExceptionError(
            f"CLM-008 refuses {strength.value} claim without explicit exception_id",
            reason="missing_exception_id",
        )
    match: EmergencyException | None = None
    for exc in registry.exceptions:
        if exc.exception_id == exception_id:
            match = exc
            break
    if match is None:
        raise EmergencyExceptionError(
            f"CLM-008 exception {exception_id!r} not found",
            reason="exception_not_found",
        )
    bounds = require_emergency_exception_bounds(
        match,
        now=clock,
        authorizing_claim=True,
    )
    if _STRENGTH_ORDER[strength] > _STRENGTH_ORDER[match.authorized_claim_strength]:
        raise EmergencyExceptionError(
            f"CLM-008 exception {exception_id!r} authorizes "
            f"{match.authorized_claim_strength.value} but {strength.value} was requested",
            reason="exceeds_authorized_strength",
        )
    return finalize_unqualified_emit_production(
        {
            "requirement_id": CLM008_REQUIREMENT_ID,
            "requested_strength": strength.value,
            "exception_id": exception_id,
            "exception_required": True,
            "authorized": True,
            "within_evidence_bounds": bounds["within_evidence_bounds"],
            "qualified": False,
        }
    )


def transition_claim_status_with_correction(
    state: ClaimGovernanceState,
    *,
    claim_id: str,
    version: str,
    new_status: ClaimStatus | str,
    actor_id: str,
    rationale: str,
    replacement_claim_id: str | None = None,
    replacement_claim_version: str | None = None,
    recorded_at: datetime | None = None,
) -> dict[str, Any]:
    """Update claim status and append CLM-009 correction linked to superseded state."""
    status = (
        new_status
        if isinstance(new_status, ClaimStatus)
        else ClaimStatus(str(new_status).strip().lower())
    )
    existing = state.registry.get(claim_id, version)
    if existing is None:
        raise ClaimGovernanceError(
            f"claim {claim_id}@{version} is not registered",
            reason="claim_not_found",
            requirement_id=CLM009_REQUIREMENT_ID,
        )
    if existing.status == status:
        raise ClaimGovernanceError(
            f"claim {claim_id}@{version} already has status {status.value}",
            reason="duplicate_transition",
            requirement_id=CLM009_REQUIREMENT_ID,
        )
    updated = state.registry.update_status(claim_id, version, status)
    state.correction_record_seq += 1
    record_id = f"status-{claim_id}-{state.correction_record_seq}"
    if status is ClaimStatus.REVOKED:
        kind = CorrectionKind.REVOCATION
        replacement_id = None
        replacement_version = None
    else:
        kind = CorrectionKind.CORRECTION
        replacement_id = replacement_claim_id or claim_id
        replacement_version = replacement_claim_version or version
    correction_digest = append_public_correction(
        state.correction_log,
        record_id=record_id,
        kind=kind,
        superseded_claim_id=claim_id,
        superseded_claim_version=version,
        actor_id=actor_id,
        rationale=rationale,
        replacement_claim_id=replacement_id,
        replacement_claim_version=replacement_version,
        recorded_at=recorded_at,
    )
    return finalize_unqualified_emit_production(
        {
            "requirement_ids": [CLM005_REQUIREMENT_ID, CLM009_REQUIREMENT_ID],
            "claim_id": updated.claim_id,
            "claim_version": updated.version,
            "previous_status": existing.status.value,
            "status": updated.status.value,
            "correction_record_id": record_id,
            "correction_digest": correction_digest,
            "correction_chain_digest": state.correction_log.chain_digest(),
            "qualified": False,
        }
    )


def build_claim_governance_report(
    state: ClaimGovernanceState,
    *,
    claim_id: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Assemble governance surfaces for experiment/report cards (fail closed)."""
    corrections_payload: dict[str, Any] | None = None
    if state.correction_log.records:
        corrections_payload = require_append_only_corrections(state.correction_log)
    claims = state.registry.all_claims()
    if claim_id and version:
        claim = state.registry.get(claim_id, version)
        if claim is None:
            raise ClaimGovernanceError(
                f"claim {claim_id}@{version} is not registered",
                reason="claim_not_found",
                requirement_id=CLM005_REQUIREMENT_ID,
            )
        claims = [claim]
    return finalize_unqualified_emit_production(
        {
            "schema": "vulcan_continuum.claim_governance_report.v1",
            "requirement_ids": [
                CLM005_REQUIREMENT_ID,
                CLM006_REQUIREMENT_ID,
                CLM008_REQUIREMENT_ID,
                CLM009_REQUIREMENT_ID,
            ],
            "registered_claim_count": len(state.registry.all_claims()),
            "claims": [
                {
                    "claim_id": c.claim_id,
                    "version": c.version,
                    "status": c.status.value,
                    "dependency_snapshot": state.get_dependency_snapshot(
                        c.claim_id, c.version
                    ),
                }
                for c in claims
            ],
            "corrections": corrections_payload,
            "active_emergency_exceptions": [
                exc.exception_id for exc in state.emergency_registry.active()
            ],
            "qualified": False,
        }
    )


def refuse_governance_without_correction_link(
  state: ClaimGovernanceState,
  *,
  claim_id: str,
  version: str,
) -> None:
    """CLM-009: revoked/requalification claims MUST have a linked correction record."""
    claim = state.registry.get(claim_id, version)
    if claim is None:
        raise ClaimGovernanceError(
            f"claim {claim_id}@{version} is not registered",
            reason="claim_not_found",
            requirement_id=CLM009_REQUIREMENT_ID,
        )
    if claim.status not in (
        ClaimStatus.REVOKED,
        ClaimStatus.REQUALIFICATION_REQUIRED,
    ):
        return
    linked = [
        r
        for r in state.correction_log.records
        if r.superseded_claim_id == claim_id
        and r.superseded_claim_version == version
    ]
    if not linked:
        raise ClaimCorrectionError(
            f"CLM-009 claim {claim_id}@{version} status {claim.status.value} "
            "requires a linked public correction record",
            reason="missing_correction_link",
        )
