"""Qualification readiness gates (fail closed; no silent qualified flips).

Public surface exposes checklist helpers and ``*_production`` APIs only.
Test-only refuse/finalize helpers (``blockers=()`` bypass) live on
``vulcan_continuum.qualification.readiness`` and are intentionally omitted
from ``__all__`` so mistaken callers do not treat them as production entrypoints.
"""

from vulcan_continuum.qualification.chaos_drills import (
    NO_CHAOS_DRILLS_BLOCKER_ID,
    ChaosDrillRecord,
    ChaosDrillRegistry,
    clear_no_chaos_drills_with_evidence,
    readiness_still_blocked_after_recordings,
    record_stub_chaos_drill,
    verify_chaos_evidence_package,
)
from vulcan_continuum.qualification.clear_gate_inventory import (
    CLEAR_GATE_INVENTORY,
    ClearGateSpec,
    assert_clear_gates_cover_readiness_blockers,
    clear_gate_blocker_ids,
)
from vulcan_continuum.qualification.evidence_clear import (
    EVIDENCE_COMPLETENESS_BLOCKER_ID,
    EvidenceGateAttempt,
    EvidenceGateRegistry,
    clear_evidence_completeness_with_evidence,
    readiness_still_blocked_after_evidence_recordings,
    record_stub_evidence_gate_attempt,
    verify_evidence_completeness_package,
)
from vulcan_continuum.qualification.live_keys_clear import (
    LIVE_PROVIDER_KEYS_BLOCKER_ID,
    LiveKeyRegistry,
    LiveKeySmokeAttempt,
    clear_live_provider_keys_with_evidence,
    readiness_still_blocked_after_live_key_recordings,
    record_stub_live_key_attempt,
)
from vulcan_continuum.qualification.model_check_clear import (
    FORMAL_MODEL_BLOCKER_ID,
    ModelCheckRegistry,
    ModelCheckRunRecord,
    clear_formal_model_with_evidence,
    readiness_still_blocked_after_model_check_recordings,
    record_stub_model_check_run,
    verify_formal_model_evidence_package,
)
from vulcan_continuum.qualification.oracle_clear import (
    STUB_ORACLE_BLOCKER_ID,
    OracleExecutionAttempt,
    OracleExecutionRegistry,
    clear_stub_oracle_with_evidence,
    readiness_still_blocked_after_oracle_recordings,
    record_stub_oracle_attempt,
    verify_oracle_evidence_package,
)
from vulcan_continuum.qualification.readiness import (
    QualificationBlocker,
    QualificationReadinessError,
    assert_not_qualified,
    finalize_unqualified_emit_production,
    is_qualified_attempt,
    qualification_blockers,
    refuse_claim_qualified_transition_production,
    refuse_qualified_flag_production,
    refuse_qualified_in_tree_production,
)
from vulcan_continuum.qualification.reproduction_clear import (
    INDEPENDENT_REPRODUCTION_BLOCKER_ID,
    ReproductionAttempt,
    ReproductionRegistry,
    clear_independent_reproduction_with_evidence,
    readiness_still_blocked_after_reproduction_recordings,
    record_stub_reproduction_attempt,
    verify_reproduction_evidence_package,
)

__all__ = [
    "CLEAR_GATE_INVENTORY",
    "ClearGateSpec",
    "EVIDENCE_COMPLETENESS_BLOCKER_ID",
    "FORMAL_MODEL_BLOCKER_ID",
    "INDEPENDENT_REPRODUCTION_BLOCKER_ID",
    "LIVE_PROVIDER_KEYS_BLOCKER_ID",
    "NO_CHAOS_DRILLS_BLOCKER_ID",
    "STUB_ORACLE_BLOCKER_ID",
    "ChaosDrillRecord",
    "ChaosDrillRegistry",
    "EvidenceGateAttempt",
    "EvidenceGateRegistry",
    "LiveKeyRegistry",
    "LiveKeySmokeAttempt",
    "ModelCheckRegistry",
    "ModelCheckRunRecord",
    "OracleExecutionAttempt",
    "OracleExecutionRegistry",
    "QualificationBlocker",
    "QualificationReadinessError",
    "ReproductionAttempt",
    "ReproductionRegistry",
    "assert_clear_gates_cover_readiness_blockers",
    "assert_not_qualified",
    "clear_evidence_completeness_with_evidence",
    "verify_evidence_completeness_package",
    "clear_formal_model_with_evidence",
    "clear_gate_blocker_ids",
    "clear_independent_reproduction_with_evidence",
    "clear_live_provider_keys_with_evidence",
    "clear_no_chaos_drills_with_evidence",
    "clear_stub_oracle_with_evidence",
    "verify_oracle_evidence_package",
    "finalize_unqualified_emit_production",
    "is_qualified_attempt",
    "qualification_blockers",
    "readiness_still_blocked_after_evidence_recordings",
    "readiness_still_blocked_after_live_key_recordings",
    "readiness_still_blocked_after_model_check_recordings",
    "readiness_still_blocked_after_oracle_recordings",
    "readiness_still_blocked_after_recordings",
    "readiness_still_blocked_after_reproduction_recordings",
    "record_stub_chaos_drill",
    "verify_chaos_evidence_package",
    "record_stub_evidence_gate_attempt",
    "record_stub_live_key_attempt",
    "record_stub_model_check_run",
    "verify_formal_model_evidence_package",
    "record_stub_oracle_attempt",
    "record_stub_reproduction_attempt",
    "verify_reproduction_evidence_package",
    "refuse_claim_qualified_transition_production",
    "refuse_qualified_flag_production",
    "refuse_qualified_in_tree_production",
]
