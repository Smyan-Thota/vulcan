"""Continuum replay laboratory (exact vs semantic; RPL-001..003, RPL-009)."""

from vulcan_continuum.replay.errors import (
    EvidenceInvalid,
    ForbiddenProviderCallError,
    ReplayError,
)
from vulcan_continuum.replay.exact import (
    CAPTURED_RESPONSE_EVENT_TYPE,
    CapturedProviderResponse,
    ExactReplayEngine,
    ExactReplayResult,
    load_bundle_for_replay,
)
from vulcan_continuum.replay.mode import ReplayMode, assert_exact_mode
from vulcan_continuum.replay.fork import (
    RPL004_REQUIREMENT_ID,
    ForkBaseState,
    ForkDivergenceRecord,
    ForkReplayError,
    content_address_base_state,
    create_fork_record,
    fork_divergence_payload,
    record_fork_divergence,
    require_fork_base_state,
)
from vulcan_continuum.replay.nondeterminism import (
    RPL008_REQUIREMENT_ID,
    NondeterminismDeclaration,
    NondeterminismDisposition,
    NondeterminismEntry,
    NondeterminismError,
    NondeterminismSource,
    declare_nondeterminism,
    require_nondeterminism_declared,
)
from vulcan_continuum.replay.semantic import (
    SemanticReplay,
    SemanticReplayConditions,
    SemanticReplayResult,
)

__all__ = [
    "CAPTURED_RESPONSE_EVENT_TYPE",
    "CapturedProviderResponse",
    "EvidenceInvalid",
    "ExactReplayEngine",
    "ExactReplayResult",
    "ForbiddenProviderCallError",
    "ForkBaseState",
    "ForkDivergenceRecord",
    "ForkReplayError",
    "NondeterminismDeclaration",
    "NondeterminismDisposition",
    "NondeterminismEntry",
    "NondeterminismError",
    "NondeterminismSource",
    "ReplayError",
    "RPL004_REQUIREMENT_ID",
    "RPL008_REQUIREMENT_ID",
    "ReplayMode",
    "SemanticReplay",
    "SemanticReplayConditions",
    "SemanticReplayResult",
    "assert_exact_mode",
    "content_address_base_state",
    "create_fork_record",
    "declare_nondeterminism",
    "fork_divergence_payload",
    "load_bundle_for_replay",
    "record_fork_divergence",
    "require_fork_base_state",
    "require_nondeterminism_declared",
]
