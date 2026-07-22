"""Wave 1 evidence substrate (EVD-001..010, PRV-003/004/009/010 start)."""

from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore
from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.capture_gap import CaptureGap
from vulcan_continuum.evidence.completeness import (
    CompletenessGap,
    CompletenessGapKind,
    CompletenessReport,
    score_evidence_completeness,
)
from vulcan_continuum.evidence.envelope import (
    EVENT_ENVELOPE_SCHEMA,
    EventEnvelope,
    EventEnvelopeError,
    envelope_content_digest,
)
from vulcan_continuum.evidence.log import (
    AppendResult,
    EvidenceLog,
    EvidenceLogError,
    EvidenceRecord,
)
from vulcan_continuum.evidence.otlp import load_otlp_mapping_notes, otlp_mapping_path
from vulcan_continuum.evidence.privacy import (
    PrivacyTransformResult,
    assert_secrets_absent,
    hash_payload,
    payload_digest,
    redact_payload,
)
from vulcan_continuum.evidence.signing import (
    BundleSignature,
    BundleVerificationResult,
    LocalTestSigningKey,
    SignatureAlgorithm,
    SignatureStatus,
    SignatureTrustStore,
)
from vulcan_continuum.evidence.model_evidence import (
    EVD005_REQUIREMENT_ID,
    MODEL_REQUEST_EVENT,
    MODEL_RESPONSE_EVENT,
    ModelEvidenceCompletenessReport,
    ModelEvidenceError,
    ModelRequestEvidence,
    ModelResponseEvidence,
    check_request_evidence,
    check_response_evidence,
    emit_model_request_event,
    emit_model_response_event,
)
from vulcan_continuum.evidence.tool_correlation import (
    EVD004_REQUIREMENT_ID,
    REQUIRED_TOOL_LIFECYCLE_EVENTS,
    TOOL_AUTHORIZATION_EVENT,
    TOOL_EXECUTION_EVENT,
    TOOL_OBSERVATION_EVENT,
    TOOL_REQUEST_EVENT,
    TOOL_RESULT_EVENT,
    ToolCorrelationError,
    ToolCorrelationGap,
    ToolCorrelationGapKind,
    ToolCorrelationReport,
    ToolCorrelationTracker,
)
from vulcan_continuum.evidence.trace_context import (
    TraceContextError,
    format_traceparent,
    parse_traceparent,
)

__all__ = [
    "AppendResult",
    "BundleManifest",
    "BundleSignature",
    "BundleVerificationError",
    "BundleVerificationResult",
    "CaptureGap",
    "CompletenessGap",
    "CompletenessGapKind",
    "CompletenessReport",
    "ContinuumArtifactStore",
    "DisconnectedVerifier",
    "EVENT_ENVELOPE_SCHEMA",
    "EventEnvelope",
    "EventEnvelopeError",
    "EvidenceLog",
    "EvidenceLogError",
    "EvidenceRecord",
    "LocalTestSigningKey",
    "PrivacyTransformResult",
    "SignatureAlgorithm",
    "SignatureStatus",
    "SignatureTrustStore",
    "TraceContextError",
    "assert_secrets_absent",
    "envelope_content_digest",
    "format_traceparent",
    "hash_payload",
    "load_otlp_mapping_notes",
    "otlp_mapping_path",
    "parse_traceparent",
    "payload_digest",
    "redact_payload",
    "EVD004_REQUIREMENT_ID",
    "EVD005_REQUIREMENT_ID",
    "MODEL_REQUEST_EVENT",
    "MODEL_RESPONSE_EVENT",
    "ModelEvidenceCompletenessReport",
    "ModelEvidenceError",
    "ModelRequestEvidence",
    "ModelResponseEvidence",
    "REQUIRED_TOOL_LIFECYCLE_EVENTS",
    "TOOL_AUTHORIZATION_EVENT",
    "TOOL_EXECUTION_EVENT",
    "TOOL_OBSERVATION_EVENT",
    "TOOL_REQUEST_EVENT",
    "TOOL_RESULT_EVENT",
    "ToolCorrelationError",
    "ToolCorrelationGap",
    "ToolCorrelationGapKind",
    "ToolCorrelationReport",
    "ToolCorrelationTracker",
    "check_request_evidence",
    "check_response_evidence",
    "emit_model_request_event",
    "emit_model_response_event",
    "score_evidence_completeness",
]
