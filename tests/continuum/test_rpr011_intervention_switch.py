"""RPR-011 provider/strategy switching as distinct intervention."""

from __future__ import annotations

import pytest

from vulcan_continuum.repair import (
    InterventionSwitchError,
    StrategySwitchKind,
    plan_provider_strategy_switch,
    switch_intervention_payload,
)
from vulcan_continuum.repair.operators import RiskTier


def test_provider_switch_creates_distinct_counterfactual_branch() -> None:
    switch = plan_provider_strategy_switch(
        prior_branch_id="branch-main",
        from_provider="openai",
        to_provider="anthropic",
        from_strategy="default",
        to_strategy="default",
        reason="provider outage",
        estimated_cost_units=1.5,
        risk_tier=RiskTier.NUDGE,
    )
    assert switch.switch_kind is StrategySwitchKind.PROVIDER
    assert switch.prior_branch_id == "branch-main"
    assert switch.counterfactual_branch_id != switch.prior_branch_id
    assert switch.estimated_cost_units == 1.5
    assert switch.risk_tier is RiskTier.NUDGE
    payload = switch_intervention_payload(switch)
    assert payload["requirement_id"] == "RPR-011"


def test_strategy_switch_creates_distinct_intervention() -> None:
    switch = plan_provider_strategy_switch(
        prior_branch_id="branch-a",
        from_provider="openai",
        to_provider="openai",
        from_strategy="cot",
        to_strategy="direct",
        reason="strategy experiment",
    )
    assert switch.switch_kind is StrategySwitchKind.STRATEGY
    assert "switch" in switch.counterfactual_branch_id


def test_refuse_unchanged_provider_and_strategy() -> None:
    with pytest.raises(InterventionSwitchError, match="RPR-011"):
        plan_provider_strategy_switch(
            prior_branch_id="branch-a",
            from_provider="openai",
            to_provider="openai",
            from_strategy="default",
            to_strategy="default",
            reason="no change",
        )
