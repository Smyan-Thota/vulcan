"""Repair operator declarations and risk-tier ladder (RPR-001, RPR-003 start)."""

from __future__ import annotations

from enum import Enum
from typing import Never

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskTier(str, Enum):
    """Ordered risk tiers for the intervention ladder (observe < nudge < patch)."""

    OBSERVE = "observe"
    NUDGE = "nudge"
    PATCH = "patch"


# Explicit ordinal so ladder comparisons do not rely on enum definition order alone.
RISK_TIER_ORDER: dict[RiskTier, int] = {
    RiskTier.OBSERVE: 0,
    RiskTier.NUDGE: 1,
    RiskTier.PATCH: 2,
}


class Reversibility(str, Enum):
    """Declared reversibility of a repair operator."""

    REVERSIBLE = "reversible"
    PARTIAL = "partial"
    IRREVERSIBLE = "irreversible"
    NOT_APPLICABLE = "not_applicable"


class RepairOperator(BaseModel):
    """RPR-001: typed repair operator with declared privileges and verification."""

    model_config = ConfigDict(frozen=True)

    operator_id: str
    risk_tier: RiskTier
    preconditions: tuple[str, ...] = Field(default_factory=tuple)
    requested_privileges: tuple[str, ...] = Field(default_factory=tuple)
    expected_effects: tuple[str, ...] = Field(default_factory=tuple)
    collateral_effects: tuple[str, ...] = Field(default_factory=tuple)
    reversibility: Reversibility
    compensations: tuple[str, ...] = Field(default_factory=tuple)
    verification_hooks: tuple[str, ...] = Field(default_factory=tuple)
    mutates_state: bool = False
    description: str = ""

    @model_validator(mode="after")
    def _validate_operator(self) -> RepairOperator:
        if not self.operator_id.strip():
            raise ValueError("operator_id is required")
        if self.mutates_state and self.risk_tier == RiskTier.OBSERVE:
            raise ValueError("observe-tier operators must not mutate state")
        if self.mutates_state and not self.verification_hooks:
            raise ValueError("mutating operators must declare verification_hooks")
        if self.risk_tier == RiskTier.PATCH and not self.mutates_state:
            raise ValueError("patch-tier operators must set mutates_state=True")
        return self

    @property
    def ladder_rank(self) -> int:
        return RISK_TIER_ORDER[self.risk_tier]


def risk_tier_less_risky(left: RiskTier, right: RiskTier) -> bool:
    """Return True when ``left`` is strictly lower risk than ``right``."""
    return RISK_TIER_ORDER[left] < RISK_TIER_ORDER[right]


# Built-in stub operators for Continuum (not legacy recipes).
OBSERVE_ONLY = RepairOperator(
    operator_id="continuum.repair.observe_only.v0",
    risk_tier=RiskTier.OBSERVE,
    preconditions=("evidence_available",),
    requested_privileges=(),
    expected_effects=("no_state_change",),
    collateral_effects=(),
    reversibility=Reversibility.NOT_APPLICABLE,
    compensations=(),
    verification_hooks=("evidence_integrity_check",),
    mutates_state=False,
    description="Observe and record only; no intervention.",
)

NUDGE_CLARIFY = RepairOperator(
    operator_id="continuum.repair.nudge_clarify.v0",
    risk_tier=RiskTier.NUDGE,
    preconditions=("ambiguous_or_missing_evidence",),
    requested_privileges=("emit_guidance",),
    expected_effects=("request_clarification",),
    collateral_effects=("may_delay_completion",),
    reversibility=Reversibility.REVERSIBLE,
    compensations=("discard_guidance",),
    verification_hooks=("guidance_receipt_recorded",),
    mutates_state=False,
    description="Ask for clarification or missing evidence (non-mutating nudge).",
)

BOUNDED_PATCH = RepairOperator(
    operator_id="continuum.repair.bounded_patch.v0",
    risk_tier=RiskTier.PATCH,
    preconditions=("localized_cause", "immutable_base_snapshot"),
    requested_privileges=("mutate", "repair_apply"),
    expected_effects=("apply_bounded_patch",),
    collateral_effects=("workspace_mutation",),
    reversibility=Reversibility.REVERSIBLE,
    compensations=("rollback_to_snapshot",),
    verification_hooks=("independent_oracle", "regression_scope_check"),
    mutates_state=True,
    description="Apply a bounded patch on a fresh branch from an immutable snapshot.",
)


class RepairOperatorRegistry:
    """Registry of declared repair operators (RPR-001)."""

    def __init__(self) -> None:
        self._operators: dict[str, RepairOperator] = {}

    def register(self, operator: RepairOperator) -> None:
        if operator.operator_id in self._operators:
            raise ValueError(f"operator already registered: {operator.operator_id}")
        self._operators[operator.operator_id] = operator

    def get(self, operator_id: str) -> RepairOperator:
        try:
            return self._operators[operator_id]
        except KeyError as exc:
            raise KeyError(f"unknown repair operator: {operator_id}") from exc

    def list_by_ladder(self) -> tuple[RepairOperator, ...]:
        """Return operators sorted by ascending risk (observe < nudge < patch)."""
        return tuple(
            sorted(self._operators.values(), key=lambda op: (op.ladder_rank, op.operator_id))
        )

    def __contains__(self, operator_id: str) -> bool:
        return operator_id in self._operators

    def __len__(self) -> int:
        return len(self._operators)


def default_repair_registry() -> RepairOperatorRegistry:
    """Return a registry seeded with observe / nudge / patch stubs."""
    registry = RepairOperatorRegistry()
    for operator in (OBSERVE_ONLY, NUDGE_CLARIFY, BOUNDED_PATCH):
        registry.register(operator)
    return registry


def assert_ladder_ordering(operators: tuple[RepairOperator, ...]) -> None:
    """Fail if observe / nudge / patch ranks violate observe < nudge < patch."""
    by_tier: dict[RiskTier, RepairOperator] = {}
    for operator in operators:
        by_tier.setdefault(operator.risk_tier, operator)
    if RiskTier.OBSERVE in by_tier and RiskTier.NUDGE in by_tier:
        if not risk_tier_less_risky(RiskTier.OBSERVE, RiskTier.NUDGE):
            raise AssertionError("observe must be less risky than nudge")
    if RiskTier.NUDGE in by_tier and RiskTier.PATCH in by_tier:
        if not risk_tier_less_risky(RiskTier.NUDGE, RiskTier.PATCH):
            raise AssertionError("nudge must be less risky than patch")
    if RiskTier.OBSERVE in by_tier and RiskTier.PATCH in by_tier:
        if not risk_tier_less_risky(RiskTier.OBSERVE, RiskTier.PATCH):
            raise AssertionError("observe must be less risky than patch")
    # Exhaustive touch for enum completeness.
    for tier in RiskTier:
        _ = RISK_TIER_ORDER[tier]
    _assert_never_extra_tier()


def _assert_never_extra_tier() -> None:
    """Compile-time-ish guard: every RiskTier has an order entry."""
    for tier in RiskTier:
        match tier:
            case RiskTier.OBSERVE | RiskTier.NUDGE | RiskTier.PATCH:
                continue
            case _ as unreachable:
                _assert_never(unreachable)


def _assert_never(value: Never) -> None:
    raise AssertionError(f"unhandled RiskTier: {value!r}")
