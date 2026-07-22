"""Provider metadata preservation for adapter interactions (ADP-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from vulcan_continuum.adapters.mode import AdapterMode
from vulcan_continuum.adapters.session import (
    InteractionStatus,
    ProviderFailureKind,
    TrialInteractionResult,
)
from vulcan_continuum.outcomes import OutcomeKind


@dataclass(frozen=True)
class ProviderMetadata:
    """Provider-side identifiers and raw timing/usage metadata (ADP-007)."""

    provider_request_id: str | None = None
    provider_response_id: str | None = None
    timing_metadata: dict[str, Any] | None = None
    usage_metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.provider_request_id is not None:
            out["provider_request_id"] = self.provider_request_id
        if self.provider_response_id is not None:
            out["provider_response_id"] = self.provider_response_id
        if self.timing_metadata is not None:
            out["timing_metadata"] = dict(self.timing_metadata)
        if self.usage_metadata is not None:
            out["usage_metadata"] = dict(self.usage_metadata)
        return out


def extract_provider_metadata(payload: Mapping[str, Any] | None) -> ProviderMetadata:
    """Extract ADP-007 metadata from a provider response payload when present."""
    if payload is None:
        return ProviderMetadata()
    request_id = payload.get("request_id") or payload.get("provider_request_id")
    response_id = payload.get("response_id") or payload.get("provider_response_id")
    timing = payload.get("timing") or payload.get("timing_metadata")
    usage = payload.get("usage") or payload.get("usage_metadata")
    return ProviderMetadata(
        provider_request_id=str(request_id) if request_id else None,
        provider_response_id=str(response_id) if response_id else None,
        timing_metadata=dict(timing) if isinstance(timing, Mapping) else None,
        usage_metadata=dict(usage) if isinstance(usage, Mapping) else None,
    )


def enrich_interaction_with_metadata(
    result: TrialInteractionResult,
    payload: Mapping[str, Any] | None,
) -> TrialInteractionResult:
    """Attach ADP-007 metadata from a provider payload onto a trial interaction result."""
    meta = extract_provider_metadata(payload)
    if not meta.to_dict():
        return result
    return TrialInteractionResult(
        mode=result.mode,
        status=result.status,
        payload=result.payload,
        failure_kind=result.failure_kind,
        outcome_kind=result.outcome_kind,
        notes=result.notes,
        audit=result.audit,
        provider_request_id=meta.provider_request_id,
        provider_response_id=meta.provider_response_id,
        timing_metadata=meta.timing_metadata,
        usage_metadata=meta.usage_metadata,
    )


def interaction_result_with_metadata(
    *,
    mode: AdapterMode,
    status: InteractionStatus,
    payload: Mapping[str, Any] | None = None,
    failure_kind: ProviderFailureKind | None = None,
    outcome_kind: OutcomeKind | None = None,
    notes: tuple[str, ...] = (),
    audit: tuple[str, ...] = (),
) -> TrialInteractionResult:
    """Build a TrialInteractionResult with ADP-007 metadata extracted from payload."""
    base = TrialInteractionResult(
        mode=mode,
        status=status,
        payload=dict(payload) if payload is not None else None,
        failure_kind=failure_kind,
        outcome_kind=outcome_kind,
        notes=notes,
        audit=audit,
    )
    return enrich_interaction_with_metadata(base, payload)
