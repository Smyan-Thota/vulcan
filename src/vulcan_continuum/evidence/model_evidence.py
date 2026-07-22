"""Model request/response evidence recording (EVD-005)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field, field_validator

from vulcan_continuum.evidence.capture_gap import CaptureGap
from vulcan_continuum.evidence.envelope import EventEnvelope

EVD005_REQUIREMENT_ID = "EVD-005"

MODEL_REQUEST_EVENT = "model.request"
MODEL_RESPONSE_EVENT = "model.response"


class ModelEvidenceError(ValueError):
    """Raised when model evidence is incomplete or invalid."""


class ModelRequestEvidence(BaseModel):
    """Required fields for model request evidence (EVD-005)."""

    provider: str
    adapter_id: str
    requested_model: str
    resolved_model_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    usage: dict[str, Any] | None = None
    provider_identifier: str | None = None
    capture_gaps: dict[str, str] = Field(default_factory=dict)

    @field_validator("provider", "adapter_id", "requested_model")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("required model evidence field must be non-empty")
        return value.strip()


class ModelResponseEvidence(BaseModel):
    """Required fields for model response evidence (EVD-005)."""

    provider: str
    adapter_id: str
    requested_model: str
    resolved_model_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    usage: dict[str, Any] | None = None
    provider_identifier: str | None = None
    provider_request_id: str | None = None
    provider_response_id: str | None = None
    capture_gaps: dict[str, str] = Field(default_factory=dict)

    @field_validator("provider", "adapter_id", "requested_model")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("required model evidence field must be non-empty")
        return value.strip()


class ModelEvidenceCompletenessReport(BaseModel):
    requirement_id: str = EVD005_REQUIREMENT_ID
    complete: bool
    missing_fields: list[str] = Field(default_factory=list)
    declared_capture_gaps: list[str] = Field(default_factory=list)
    audit: list[str] = Field(default_factory=list)


_REQUIRED_REQUEST_FIELDS = (
    "provider",
    "adapter_id",
    "requested_model",
    "parameters",
    "capture_gaps",
)

_REQUIRED_RESPONSE_FIELDS = _REQUIRED_REQUEST_FIELDS + (
    "usage",
    "provider_identifier",
)


def _check_fields(
    evidence: ModelRequestEvidence | ModelResponseEvidence,
    required: tuple[str, ...],
) -> ModelEvidenceCompletenessReport:
    missing: list[str] = []
    gaps: list[str] = []
    audit = ["evd005_completeness_check"]

    # usage / provider_identifier / resolved_model_id are gap-declarable;
    # do not treat bare None as incomplete when capture_gaps covers them.
    gap_declarable = frozenset({"usage", "provider_identifier", "resolved_model_id"})

    for name in required:
        if name in gap_declarable:
            continue
        value = getattr(evidence, name)
        if name == "parameters":
            if value is None:
                missing.append(name)
            continue
        if name == "capture_gaps":
            if value is None:
                missing.append(name)
            else:
                for key, gap in value.items():
                    if gap in (
                        CaptureGap.UNAVAILABLE.value,
                        CaptureGap.NOT_CAPTURED.value,
                    ):
                        gaps.append(f"{key}:{gap}")
            continue
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(name)

    # usage / provider_identifier may be gap-declared instead of present.
    if isinstance(evidence, ModelResponseEvidence):
        if evidence.usage is None and "usage" not in evidence.capture_gaps:
            missing.append("usage")
        if (
            evidence.provider_identifier is None
            and "provider_identifier" not in evidence.capture_gaps
        ):
            missing.append("provider_identifier")
        if (
            evidence.resolved_model_id is None
            and "resolved_model_id" not in evidence.capture_gaps
        ):
            missing.append("resolved_model_id")

    complete = not missing
    if complete:
        audit.append("evd005_complete")
    else:
        audit.append("evd005_incomplete")

    return ModelEvidenceCompletenessReport(
        complete=complete,
        missing_fields=missing,
        declared_capture_gaps=gaps,
        audit=audit,
    )


def check_request_evidence(evidence: ModelRequestEvidence) -> ModelEvidenceCompletenessReport:
    return _check_fields(evidence, _REQUIRED_REQUEST_FIELDS)


def check_response_evidence(
    evidence: ModelResponseEvidence,
) -> ModelEvidenceCompletenessReport:
    return _check_fields(evidence, _REQUIRED_RESPONSE_FIELDS)


def emit_model_request_event(
    *,
    trial_id: str,
    run_id: str,
    trace_id: str,
    actor: str,
    evidence: ModelRequestEvidence,
    monotonic_seq: int,
    provenance: dict[str, Any] | None = None,
) -> EventEnvelope:
    report = check_request_evidence(evidence)
    if not report.complete:
        raise ModelEvidenceError(
            f"incomplete model request evidence: {report.missing_fields}"
        )
    prov = {"requirement_id": EVD005_REQUIREMENT_ID}
    if provenance:
        prov.update(provenance)
    return EventEnvelope.create(
        trial_id=trial_id,
        run_id=run_id,
        trace_id=trace_id,
        actor=actor,
        event_type=MODEL_REQUEST_EVENT,
        wall_time=datetime.now(timezone.utc),
        monotonic_seq=monotonic_seq,
        provenance=prov,
        payload=evidence.model_dump(),
    )


def emit_model_response_event(
    *,
    trial_id: str,
    run_id: str,
    trace_id: str,
    actor: str,
    evidence: ModelResponseEvidence,
    monotonic_seq: int,
    provenance: dict[str, Any] | None = None,
) -> EventEnvelope:
    report = check_response_evidence(evidence)
    if not report.complete:
        raise ModelEvidenceError(
            f"incomplete model response evidence: {report.missing_fields}"
        )
    prov = {"requirement_id": EVD005_REQUIREMENT_ID}
    if provenance:
        prov.update(provenance)
    return EventEnvelope.create(
        trial_id=trial_id,
        run_id=run_id,
        trace_id=trace_id,
        actor=actor,
        event_type=MODEL_RESPONSE_EVENT,
        wall_time=datetime.now(timezone.utc),
        monotonic_seq=monotonic_seq,
        provenance=prov,
        payload=evidence.model_dump(),
    )
