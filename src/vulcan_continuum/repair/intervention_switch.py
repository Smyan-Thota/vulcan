"""Provider/strategy switching as distinct intervention (RPR-011).

Provider or strategy switching MUST be modeled as a distinct intervention with
its own cost, risk, and counterfactual.
"""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from vulcan_continuum.repair.operators import RiskTier

RPR011_REQUIREMENT_ID = "RPR-011"


class StrategySwitchKind(str, Enum):
    """Kinds of provider/strategy switches that create distinct interventions."""

    PROVIDER = "provider"
    STRATEGY = "strategy"
    PROVIDER_AND_STRATEGY = "provider_and_strategy"


class InterventionSwitchError(ValueError):
    """Raised when a provider/strategy switch would be silently collapsed (RPR-011)."""


class ProviderStrategySwitch(BaseModel):
    """Distinct intervention record for provider or strategy switching (RPR-011)."""

    model_config = ConfigDict(frozen=True)

    intervention_id: str
    switch_kind: StrategySwitchKind
    from_provider: str
    to_provider: str
    from_strategy: str
    to_strategy: str
    prior_branch_id: str
    counterfactual_branch_id: str
    estimated_cost_units: float = Field(ge=0.0)
    risk_tier: RiskTier
    reason: str
    requirement_id: str = RPR011_REQUIREMENT_ID

    @field_validator("reason", "prior_branch_id", "counterfactual_branch_id")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("field is required and must be non-empty")
        return value.strip()

    @model_validator(mode="after")
    def _distinct_intervention(self) -> ProviderStrategySwitch:
        provider_changed = self.from_provider.strip() != self.to_provider.strip()
        strategy_changed = self.from_strategy.strip() != self.to_strategy.strip()
        if not provider_changed and not strategy_changed:
            raise ValueError(
                "RPR-011 requires a material provider or strategy change; "
                "identical from/to is not a distinct intervention"
            )
        if self.prior_branch_id == self.counterfactual_branch_id:
            raise ValueError(
                "RPR-011 counterfactual_branch_id must differ from prior_branch_id"
            )
        expected_kind: StrategySwitchKind
        if provider_changed and strategy_changed:
            expected_kind = StrategySwitchKind.PROVIDER_AND_STRATEGY
        elif provider_changed:
            expected_kind = StrategySwitchKind.PROVIDER
        else:
            expected_kind = StrategySwitchKind.STRATEGY
        if self.switch_kind is not expected_kind:
            raise ValueError(
                f"switch_kind={self.switch_kind.value!r} does not match "
                f"observed change ({expected_kind.value!r})"
            )
        return self


def plan_provider_strategy_switch(
    *,
    prior_branch_id: str,
    from_provider: str,
    to_provider: str,
    from_strategy: str,
    to_strategy: str,
    reason: str,
    estimated_cost_units: float = 0.0,
    risk_tier: RiskTier = RiskTier.NUDGE,
    intervention_id: str | None = None,
    branch_marker: str = "switch",
) -> ProviderStrategySwitch:
    """Plan a provider/strategy switch as a distinct intervention (RPR-011)."""
    provider_changed = from_provider.strip() != to_provider.strip()
    strategy_changed = from_strategy.strip() != to_strategy.strip()
    if not provider_changed and not strategy_changed:
        raise InterventionSwitchError(
            "RPR-011 refuses silent continuation: provider and strategy unchanged"
        )
    branch = prior_branch_id.strip()
    if not branch:
        raise InterventionSwitchError("prior_branch_id is required (RPR-011)")
    text = reason.strip()
    if not text:
        raise InterventionSwitchError("switch reason is required (RPR-011)")
    marker = branch_marker.strip() or "switch"

    if provider_changed and strategy_changed:
        kind = StrategySwitchKind.PROVIDER_AND_STRATEGY
        suffix = f"{to_provider.strip()}:{to_strategy.strip()}"
    elif provider_changed:
        kind = StrategySwitchKind.PROVIDER
        suffix = to_provider.strip()
    else:
        kind = StrategySwitchKind.STRATEGY
        suffix = to_strategy.strip()

    new_branch = f"{branch}:{marker}:{suffix}:{uuid.uuid4().hex[:8]}"
    if new_branch == branch:
        raise InterventionSwitchError(
            "RPR-011 switch must create a distinct counterfactual branch"
        )

    return ProviderStrategySwitch(
        intervention_id=intervention_id or f"switch_{uuid.uuid4().hex[:12]}",
        switch_kind=kind,
        from_provider=from_provider.strip(),
        to_provider=to_provider.strip(),
        from_strategy=from_strategy.strip(),
        to_strategy=to_strategy.strip(),
        prior_branch_id=branch,
        counterfactual_branch_id=new_branch,
        estimated_cost_units=estimated_cost_units,
        risk_tier=risk_tier,
        reason=text,
    )


def switch_intervention_payload(switch: ProviderStrategySwitch) -> dict[str, Any]:
    """Serialize a provider/strategy switch for evidence emission."""
    return {
        "intervention_id": switch.intervention_id,
        "switch_kind": switch.switch_kind.value,
        "from_provider": switch.from_provider,
        "to_provider": switch.to_provider,
        "from_strategy": switch.from_strategy,
        "to_strategy": switch.to_strategy,
        "prior_branch_id": switch.prior_branch_id,
        "counterfactual_branch_id": switch.counterfactual_branch_id,
        "estimated_cost_units": switch.estimated_cost_units,
        "risk_tier": switch.risk_tier.value,
        "reason": switch.reason,
        "requirement_id": switch.requirement_id,
    }
