"""Repair package: operator ladder, plans, independent authorization (RPR-001/002/004)."""

from vulcan_continuum.repair.counterfactual import (
    CounterfactualPair,
    CounterfactualPairError,
    CounterfactualPairRegistry,
    RepairOutcomeClaim,
    accept_repair_outcome,
)
from vulcan_continuum.repair.ladder import (
    RepairAuthorization,
    RepairAuthorizationError,
    authorize_repair,
    ladder_ranks_observe_lt_nudge_lt_patch,
    propose_repair,
    select_least_risky,
)
from vulcan_continuum.repair.operators import (
    BOUNDED_PATCH,
    NUDGE_CLARIFY,
    OBSERVE_ONLY,
    RISK_TIER_ORDER,
    RepairOperator,
    RepairOperatorRegistry,
    Reversibility,
    RiskTier,
    assert_ladder_ordering,
    default_repair_registry,
    risk_tier_less_risky,
)
from vulcan_continuum.repair.plan import (
    NEVER_AUTO_APPLY_CLASSES,
    NEVER_AUTO_APPLY_REPAIRABILITY,
    RepairPlan,
    RepairPlanError,
    RepairabilityClass,
    is_never_auto_applied,
)

__all__ = [
    "CounterfactualPair",
    "CounterfactualPairError",
    "CounterfactualPairRegistry",
    "RepairOutcomeClaim",
    "accept_repair_outcome",
    "BOUNDED_PATCH",
    "NEVER_AUTO_APPLY_CLASSES",
    "NEVER_AUTO_APPLY_REPAIRABILITY",
    "NUDGE_CLARIFY",
    "OBSERVE_ONLY",
    "RISK_TIER_ORDER",
    "RepairAuthorization",
    "RepairAuthorizationError",
    "RepairOperator",
    "RepairOperatorRegistry",
    "RepairPlan",
    "RepairPlanError",
    "RepairabilityClass",
    "Reversibility",
    "RiskTier",
    "assert_ladder_ordering",
    "authorize_repair",
    "default_repair_registry",
    "is_never_auto_applied",
    "ladder_ranks_observe_lt_nudge_lt_patch",
    "propose_repair",
    "risk_tier_less_risky",
    "select_least_risky",
]
