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

__all__ = [
    "NO_CHAOS_DRILLS_BLOCKER_ID",
    "ChaosDrillRecord",
    "ChaosDrillRegistry",
    "QualificationBlocker",
    "QualificationReadinessError",
    "assert_not_qualified",
    "clear_no_chaos_drills_with_evidence",
    "finalize_unqualified_emit_production",
    "is_qualified_attempt",
    "qualification_blockers",
    "readiness_still_blocked_after_recordings",
    "record_stub_chaos_drill",
    "refuse_claim_qualified_transition_production",
    "refuse_qualified_flag_production",
    "refuse_qualified_in_tree_production",
]
