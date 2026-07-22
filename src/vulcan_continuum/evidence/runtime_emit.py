"""Runtime emission of EVD-004/005 into EvidenceLog during adapter invoke.

Fail closed: never invent success evidence without declared capture gaps.
Optional sink — when neither evidence_log nor callback is provided, emit is
a no-op (callers must attach a sink for durable evidence).

This module stays free of adapter imports to avoid circular dependencies;
callers pass already-extracted tool decisions and request mappings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol

from vulcan_continuum.evidence.capture_gap import CaptureGap
from vulcan_continuum.evidence.clock_metadata import (
    ClockMetadata,
    merge_clock_into_provenance,
)
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.model_evidence import (
    EVD005_REQUIREMENT_ID,
    ModelEvidenceError,
    ModelRequestEvidence,
    ModelResponseEvidence,
    emit_model_request_event,
    emit_model_response_event,
)
from vulcan_continuum.evidence.sequence import ConcurrentSequenceAllocator
from vulcan_continuum.evidence.tool_correlation import ToolCorrelationTracker

EvidenceCallback = Callable[[EventEnvelope], None]


class EvidenceSinkError(ValueError):
    """Raised when runtime evidence emission fails closed."""


class ToolAuthDecisionLike(Protocol):
    """Minimal tool-auth surface needed for EVD-004 emission."""

    tool_name: str
    audit_tag: str
    requirement_id: str

    @property
    def allowed(self) -> bool: ...


@dataclass
class AdapterEvidenceContext:
    """Context for emitting EVD-004/005 during live/simulated invoke."""

    trial_id: str
    run_id: str
    trace_id: str
    actor: str
    adapter_id: str
    provider: str = "unknown"
    evidence_log: EvidenceLog | None = None
    callback: EvidenceCallback | None = None
    sequence: ConcurrentSequenceAllocator = field(
        default_factory=lambda: ConcurrentSequenceAllocator(domain="adapter_evidence")
    )
    provenance_extras: dict[str, Any] = field(default_factory=dict)
    clock_metadata: ClockMetadata | None = None
    tool_tracker: ToolCorrelationTracker | None = field(default=None, repr=False)
    emitted: list[EventEnvelope] = field(default_factory=list, repr=False)
    _model_request_emitted: bool = field(default=False, repr=False)

    def __post_init__(self) -> None:
        if not self.trial_id.strip() or not self.run_id.strip() or not self.trace_id.strip():
            raise EvidenceSinkError(
                "AdapterEvidenceContext requires non-empty trial_id, run_id, trace_id"
            )
        if not self.adapter_id.strip():
            raise EvidenceSinkError("adapter_id is required for EVD-005 emission")
        # EVD-012: same clock provenance shape as harness ``_event_provenance``.
        self.provenance_extras = merge_clock_into_provenance(
            dict(self.provenance_extras),
            self.clock_metadata,
        )
        if self.tool_tracker is None:
            self.tool_tracker = ToolCorrelationTracker(
                trial_id=self.trial_id,
                run_id=self.run_id,
                trace_id=self.trace_id,
                actor=self.actor,
                sequence=self.sequence,
                provenance_extras=dict(self.provenance_extras),
            )
        else:
            # Keep caller-supplied tracker aligned with merged clock provenance.
            merged = merge_clock_into_provenance(
                dict(self.tool_tracker.provenance_extras),
                self.clock_metadata,
            )
            self.tool_tracker.provenance_extras = merged

    @property
    def active(self) -> bool:
        """True when a durable sink or callback is attached."""
        return self.evidence_log is not None or self.callback is not None

    def event_provenance(self) -> dict[str, Any]:
        """Provenance for emit paths — includes EVD-012 clock metadata."""
        return dict(self.provenance_extras)

    def _deliver(self, envelope: EventEnvelope) -> EventEnvelope:
        self.emitted.append(envelope)
        if self.evidence_log is not None:
            self.evidence_log.append(envelope)
        if self.callback is not None:
            self.callback(envelope)
        return envelope

    def emit_tool_lifecycle_for_decisions(
        self,
        *,
        decisions: tuple[ToolAuthDecisionLike, ...],
        invoke_succeeded: bool,
        result_status: str | None = None,
        observation: dict[str, Any] | None = None,
    ) -> list[EventEnvelope]:
        """Emit correlated EVD-004 stages for authorized/denied tools.

        On allow + successful invoke: request → authorization → execution →
        result → observation. On deny: request → authorization only.
        Never fabricates a complete success lifecycle after deny.
        """
        if not self.active:
            return []
        if self.tool_tracker is None:
            raise EvidenceSinkError("tool_tracker missing")

        out: list[EventEnvelope] = []
        for decision in decisions:
            tool_name = decision.tool_name
            req = self.tool_tracker.emit_request(tool_name=tool_name)
            out.append(self._deliver(req))
            corr = str(req.provenance["correlation_id"])

            auth = self.tool_tracker.emit_authorization(
                correlation_id=corr,
                tool_name=tool_name,
                allowed=decision.allowed,
                audit_tag=decision.audit_tag,
                payload={"requirement_id": decision.requirement_id},
            )
            out.append(self._deliver(auth))

            if not decision.allowed:
                # Deny path: do not invent execution/result/observation success.
                continue

            if not invoke_succeeded:
                # Auth allowed but invoke failed — leave correlation incomplete
                # rather than inventing success stages.
                continue

            exec_ev = self.tool_tracker.emit_execution(
                correlation_id=corr,
                tool_name=tool_name,
                payload={"simulated_lifecycle": True},
            )
            out.append(self._deliver(exec_ev))

            status = result_status or "ok"
            result_ev = self.tool_tracker.emit_result(
                correlation_id=corr,
                tool_name=tool_name,
                status=status,
            )
            out.append(self._deliver(result_ev))

            obs_payload = observation or {
                "source": "adapter_invoke_lifecycle",
                "note": "boundary observation stub; not worker self-report alone",
            }
            obs_ev = self.tool_tracker.emit_observation(
                correlation_id=corr,
                tool_name=tool_name,
                observation=dict(obs_payload),
            )
            out.append(self._deliver(obs_ev))

        return out

    def emit_model_request_from_invoke(
        self,
        request: Mapping[str, Any],
    ) -> EventEnvelope | None:
        """Emit EVD-005 model.request; declare gaps rather than invent fields."""
        if not self.active:
            return None
        if self._model_request_emitted:
            raise EvidenceSinkError("model.request already emitted for this invoke")

        evidence = build_model_request_evidence(
            request=request,
            adapter_id=self.adapter_id,
            provider=self.provider,
        )
        envelope = emit_model_request_event(
            trial_id=self.trial_id,
            run_id=self.run_id,
            trace_id=self.trace_id,
            actor=self.actor,
            evidence=evidence,
            monotonic_seq=self.sequence.next(),
            provenance=self.event_provenance(),
        )
        self._model_request_emitted = True
        return self._deliver(envelope)

    def emit_model_response_from_result(
        self,
        request: Mapping[str, Any],
        *,
        payload: Mapping[str, Any] | None,
        invoke_succeeded: bool,
        provider_request_id: str | None = None,
        provider_response_id: str | None = None,
        usage_metadata: Mapping[str, Any] | None = None,
    ) -> EventEnvelope | None:
        """Emit EVD-005 model.response with gaps; refuse invented complete success."""
        if not self.active:
            return None

        evidence = build_model_response_evidence(
            request=request,
            adapter_id=self.adapter_id,
            provider=self.provider,
            payload=payload,
            invoke_succeeded=invoke_succeeded,
            provider_request_id=provider_request_id,
            provider_response_id=provider_response_id,
            usage_metadata=usage_metadata,
        )
        envelope = emit_model_response_event(
            trial_id=self.trial_id,
            run_id=self.run_id,
            trace_id=self.trace_id,
            actor=self.actor,
            evidence=evidence,
            monotonic_seq=self.sequence.next(),
            provenance=self.event_provenance(),
        )
        return self._deliver(envelope)


def _extract_requested_model(request: Mapping[str, Any]) -> tuple[str | None, str | None, dict[str, Any]]:
    alias = (
        request.get("model")
        or request.get("requested_alias")
        or request.get("requested_model")
    )
    if not isinstance(alias, str) or not alias.strip():
        return None, None, {}
    resolved = request.get("resolved_model_id") or request.get("resolved_model")
    if resolved is not None and not isinstance(resolved, str):
        resolved = str(resolved)
    if not resolved or not str(resolved).strip():
        resolved = alias.strip()
    defaults_raw = (
        request.get("provider_defaults")
        or request.get("parameters")
        or request.get("generation_config")
        or {}
    )
    defaults: dict[str, Any] = (
        dict(defaults_raw) if isinstance(defaults_raw, Mapping) else {}
    )
    return alias.strip(), str(resolved).strip(), defaults


def build_model_request_evidence(
    *,
    request: Mapping[str, Any],
    adapter_id: str,
    provider: str,
) -> ModelRequestEvidence:
    """Build request evidence; declare capture gaps for missing fields."""
    gaps: dict[str, str] = {}
    requested, resolved, parameters = _extract_requested_model(request)

    if requested is None:
        raise ModelEvidenceError(
            "incomplete model request evidence: cannot invent requested_model "
            "without fingerprint; declare model in request or omit EVD-005 emit "
            f"({EVD005_REQUIREMENT_ID})"
        )

    provider_id = request.get("provider") or provider
    if not isinstance(provider_id, str) or not provider_id.strip():
        provider_id = provider
        gaps["provider"] = CaptureGap.NOT_CAPTURED.value

    if resolved is None or not str(resolved).strip():
        gaps["resolved_model_id"] = CaptureGap.NOT_CAPTURED.value
        resolved = None

    return ModelRequestEvidence(
        provider=str(provider_id).strip() or "unknown",
        adapter_id=adapter_id,
        requested_model=requested,
        resolved_model_id=resolved,
        parameters=parameters,
        capture_gaps=gaps,
    )


def build_model_response_evidence(
    *,
    request: Mapping[str, Any],
    adapter_id: str,
    provider: str,
    payload: Mapping[str, Any] | None,
    invoke_succeeded: bool,
    provider_request_id: str | None = None,
    provider_response_id: str | None = None,
    usage_metadata: Mapping[str, Any] | None = None,
) -> ModelResponseEvidence:
    """Build response evidence with mandatory gap declarations for missing fields.

    Refuses inventing success metadata: missing usage / provider_identifier /
    resolved_model_id must be gap-declared, never fabricated.
    """
    base = build_model_request_evidence(
        request=request,
        adapter_id=adapter_id,
        provider=provider,
    )
    gaps = dict(base.capture_gaps)

    usage: dict[str, Any] | None = None
    if usage_metadata is not None:
        usage = dict(usage_metadata)
    elif payload is not None:
        raw_usage = payload.get("usage") or payload.get("usage_metadata")
        if isinstance(raw_usage, Mapping):
            usage = dict(raw_usage)
    if usage is None:
        gaps["usage"] = CaptureGap.NOT_CAPTURED.value

    provider_identifier: str | None = None
    if payload is not None:
        for key in ("provider_identifier", "id", "response_id", "provider_response_id"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                provider_identifier = val.strip()
                break
    if provider_response_id and not provider_identifier:
        provider_identifier = provider_response_id
    if provider_identifier is None:
        gaps["provider_identifier"] = CaptureGap.NOT_CAPTURED.value

    resolved = base.resolved_model_id
    if payload is not None:
        payload_resolved = payload.get("resolved_model_id") or payload.get("model")
        if isinstance(payload_resolved, str) and payload_resolved.strip():
            resolved = payload_resolved.strip()
            gaps.pop("resolved_model_id", None)
    if resolved is None:
        gaps["resolved_model_id"] = CaptureGap.NOT_CAPTURED.value

    # Never invent a "successful complete" response when usage is missing
    # without gaps — gaps are always declared above for missing fields.
    if invoke_succeeded and usage is None and "usage" not in gaps:
        raise ModelEvidenceError(
            "refusing invented EVD-005 success: usage missing without capture_gaps"
        )

    req_id = provider_request_id
    if req_id is None and payload is not None:
        raw = payload.get("request_id") or payload.get("provider_request_id")
        if isinstance(raw, str) and raw.strip():
            req_id = raw.strip()

    resp_id = provider_response_id
    if resp_id is None and payload is not None:
        raw = payload.get("response_id") or payload.get("provider_response_id")
        if isinstance(raw, str) and raw.strip():
            resp_id = raw.strip()

    return ModelResponseEvidence(
        provider=base.provider,
        adapter_id=adapter_id,
        requested_model=base.requested_model,
        resolved_model_id=resolved,
        parameters=dict(base.parameters),
        usage=usage,
        provider_identifier=provider_identifier,
        provider_request_id=req_id,
        provider_response_id=resp_id,
        capture_gaps=gaps,
    )


def resolve_provider_from_request(
    request: Mapping[str, Any],
    *,
    default: str = "unknown",
) -> str:
    raw = request.get("provider")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return default
