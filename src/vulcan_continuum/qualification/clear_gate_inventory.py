"""Machine-readable inventory: each readiness blocker has a refuse-always clear gate.

Wave-0: these clear APIs exist so callers cannot silently drop blockers via
side channels. Invoking them with stub evidence must raise; they must not
return a shortened checklist.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from vulcan_continuum.qualification.chaos_drills import (
    NO_CHAOS_DRILLS_BLOCKER_ID,
    ChaosDrillRegistry,
    clear_no_chaos_drills_with_evidence,
)
from vulcan_continuum.qualification.evidence_clear import (
    EVIDENCE_COMPLETENESS_BLOCKER_ID,
    EvidenceGateRegistry,
    clear_evidence_completeness_with_evidence,
)
from vulcan_continuum.qualification.live_keys_clear import (
    LIVE_PROVIDER_KEYS_BLOCKER_ID,
    LiveKeyRegistry,
    clear_live_provider_keys_with_evidence,
)
from vulcan_continuum.qualification.model_check_clear import (
    FORMAL_MODEL_BLOCKER_ID,
    ModelCheckRegistry,
    clear_formal_model_with_evidence,
)
from vulcan_continuum.qualification.oracle_clear import (
    STUB_ORACLE_BLOCKER_ID,
    OracleExecutionRegistry,
    clear_stub_oracle_with_evidence,
)
from vulcan_continuum.qualification.readiness import QualificationBlocker, qualification_blockers
from vulcan_continuum.qualification.reproduction_clear import (
    INDEPENDENT_REPRODUCTION_BLOCKER_ID,
    ReproductionRegistry,
    clear_independent_reproduction_with_evidence,
)

ClearFn = Callable[..., list[QualificationBlocker]]


@dataclass(frozen=True)
class ClearGateSpec:
    """One blocker ↔ refuse-always clear API binding."""

    blocker_id: str
    clear_fn: ClearFn
    registry_factory: Callable[[], Any]
    module: str


CLEAR_GATE_INVENTORY: tuple[ClearGateSpec, ...] = (
    ClearGateSpec(
        blocker_id=LIVE_PROVIDER_KEYS_BLOCKER_ID,
        clear_fn=clear_live_provider_keys_with_evidence,
        registry_factory=LiveKeyRegistry,
        module="vulcan_continuum.qualification.live_keys_clear",
    ),
    ClearGateSpec(
        blocker_id=STUB_ORACLE_BLOCKER_ID,
        clear_fn=clear_stub_oracle_with_evidence,
        registry_factory=OracleExecutionRegistry,
        module="vulcan_continuum.qualification.oracle_clear",
    ),
    ClearGateSpec(
        blocker_id=NO_CHAOS_DRILLS_BLOCKER_ID,
        clear_fn=clear_no_chaos_drills_with_evidence,
        registry_factory=ChaosDrillRegistry,
        module="vulcan_continuum.qualification.chaos_drills",
    ),
    ClearGateSpec(
        blocker_id=FORMAL_MODEL_BLOCKER_ID,
        clear_fn=clear_formal_model_with_evidence,
        registry_factory=ModelCheckRegistry,
        module="vulcan_continuum.qualification.model_check_clear",
    ),
    ClearGateSpec(
        blocker_id=INDEPENDENT_REPRODUCTION_BLOCKER_ID,
        clear_fn=clear_independent_reproduction_with_evidence,
        registry_factory=ReproductionRegistry,
        module="vulcan_continuum.qualification.reproduction_clear",
    ),
    ClearGateSpec(
        blocker_id=EVIDENCE_COMPLETENESS_BLOCKER_ID,
        clear_fn=clear_evidence_completeness_with_evidence,
        registry_factory=EvidenceGateRegistry,
        module="vulcan_continuum.qualification.evidence_clear",
    ),
)


def clear_gate_blocker_ids() -> frozenset[str]:
    """Return blocker IDs covered by refuse-always clear gates."""
    return frozenset(spec.blocker_id for spec in CLEAR_GATE_INVENTORY)


def assert_clear_gates_cover_readiness_blockers() -> Mapping[str, Any]:
    """Fail closed if checklist blockers and clear-gate inventory diverge."""
    live_ids = {b.blocker_id for b in qualification_blockers()}
    gate_ids = clear_gate_blocker_ids()
    if len(CLEAR_GATE_INVENTORY) != len(gate_ids):
        raise AssertionError(
            "CLEAR_GATE_INVENTORY has duplicate blocker_id entries: "
            f"rows={len(CLEAR_GATE_INVENTORY)} unique={len(gate_ids)}"
        )
    missing_gates = sorted(live_ids - gate_ids)
    orphan_gates = sorted(gate_ids - live_ids)
    if missing_gates or orphan_gates:
        raise AssertionError(
            "clear-gate inventory out of sync with qualification_blockers(): "
            f"missing_gates={missing_gates} orphan_gates={orphan_gates}"
        )
    return {
        "blocker_count": len(live_ids),
        "clear_gate_count": len(gate_ids),
        "blocker_ids": sorted(live_ids),
        "qualified": False,
        "note": "inventory sync only; does not clear blockers or imply qualified",
    }
