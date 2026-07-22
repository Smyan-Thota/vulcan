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
    "score_evidence_completeness",
]
