"""Harness ↔ adapter integration: mode propagation, capture, exact replay (ADP-003/006/007/011)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from vulcan_continuum.adapters.errors import ProviderFailoverError
from vulcan_continuum.adapters.metadata import (
    ProviderMetadata,
    enrich_interaction_with_metadata,
    extract_provider_metadata,
)
from vulcan_continuum.adapters.mode import AdapterMode
from vulcan_continuum.adapters.session import (
    LiveAdapterSession,
    RecordedAdapterSession,
    SimulatedAdapterSession,
    TrialInteractionResult,
)
from vulcan_continuum.repair.intervention_switch import (
    InterventionSwitchError,
    ProviderStrategySwitch,
    RPR011_REQUIREMENT_ID,
    plan_provider_strategy_switch,
    switch_intervention_payload,
)
from vulcan_continuum.repair.operators import RiskTier
from vulcan_continuum.replay.exact import CAPTURED_RESPONSE_EVENT_TYPE, ExactReplayResult

AdapterSession = LiveAdapterSession | RecordedAdapterSession | SimulatedAdapterSession

__all__ = [
    "AdapterSession",
    "ProviderFailoverDecision",
    "ProviderMetadata",
    "enrich_interaction_with_metadata",
    "extract_provider_metadata",
    "interaction_to_trial_result_card",
    "plan_provider_failover",
    "replay_result_to_trial_cards",
]


@dataclass(frozen=True)
class ProviderFailoverDecision:
    """Cross-provider failover as a distinct RPR-011 intervention branch (ADP-011)."""

    prior_branch_id: str
    new_treatment_branch_id: str
    from_provider: str
    to_provider: str
    reason: str
    intervention_switch: ProviderStrategySwitch
    from_strategy: str = "default"
    to_strategy: str = "default"

    @property
    def estimated_cost_units(self) -> float:
        return self.intervention_switch.estimated_cost_units

    @property
    def risk_tier(self) -> RiskTier:
        return self.intervention_switch.risk_tier

    def to_payload(self) -> dict[str, Any]:
        """Serialize failover + distinct intervention fields for evidence."""
        switch_payload = switch_intervention_payload(self.intervention_switch)
        return {
            "prior_branch_id": self.prior_branch_id,
            "new_treatment_branch_id": self.new_treatment_branch_id,
            "from_provider": self.from_provider,
            "to_provider": self.to_provider,
            "from_strategy": self.from_strategy,
            "to_strategy": self.to_strategy,
            "reason": self.reason,
            "silent_continuation": False,
            "failover_is_distinct_intervention": True,
            "requirement_ids": ["ADP-011", RPR011_REQUIREMENT_ID],
            "intervention_switch": switch_payload,
        }


def plan_provider_failover(
    *,
    current_branch_id: str,
    from_provider: str,
    to_provider: str,
    reason: str,
    silent_continuation: bool = False,
    from_strategy: str = "default",
    to_strategy: str = "default",
    estimated_cost_units: float = 1.0,
    risk_tier: RiskTier = RiskTier.NUDGE,
) -> ProviderFailoverDecision:
    """Plan cross-provider failover as a distinct RPR-011 intervention (ADP-011).

    Composes with ``plan_provider_strategy_switch`` so failover carries cost,
    risk, and a counterfactual branch — never silent continuation.
    """
    if silent_continuation:
        raise ProviderFailoverError(
            "cross-provider failover must not silently continue the same treatment branch "
            f"(ADP-011): {from_provider!r} -> {to_provider!r}"
        )
    from_norm = from_provider.strip()
    to_norm = to_provider.strip()
    if not from_norm or not to_norm:
        raise ProviderFailoverError("failover requires non-empty from_provider and to_provider")
    if from_norm == to_norm:
        raise ProviderFailoverError(
            "same-provider retry is not cross-provider failover (ADP-011)"
        )
    text = reason.strip()
    if not text:
        raise ProviderFailoverError("failover requires a non-empty reason (ADP-011)")
    branch = current_branch_id.strip()
    if not branch:
        raise ProviderFailoverError("failover requires a non-empty current_branch_id (ADP-011)")

    try:
        switch = plan_provider_strategy_switch(
            prior_branch_id=branch,
            from_provider=from_norm,
            to_provider=to_norm,
            from_strategy=from_strategy,
            to_strategy=to_strategy,
            reason=text,
            estimated_cost_units=estimated_cost_units,
            risk_tier=risk_tier,
            intervention_id=f"failover_{uuid.uuid4().hex[:12]}",
            branch_marker="failover",
        )
    except InterventionSwitchError as exc:
        raise ProviderFailoverError(
            f"failover refused as silent/non-distinct intervention (RPR-011/ADP-011): {exc}"
        ) from exc

    if switch.counterfactual_branch_id == branch:
        raise ProviderFailoverError(
            "failover must create a distinct treatment branch (ADP-011)"
        )

    return ProviderFailoverDecision(
        prior_branch_id=switch.prior_branch_id,
        new_treatment_branch_id=switch.counterfactual_branch_id,
        from_provider=from_norm,
        to_provider=to_norm,
        reason=text,
        intervention_switch=switch,
        from_strategy=from_strategy.strip() or "default",
        to_strategy=to_strategy.strip() or "default",
    )


def interaction_to_trial_result_card(result: TrialInteractionResult) -> dict[str, Any]:
    """Propagate ADAPTER_MODE and interaction fields for trial-level result surfaces (ADP-003)."""
    card = result.to_result_card()
    card["event_type"] = "adapter.interaction"
    return card


def replay_result_to_trial_cards(result: ExactReplayResult) -> list[dict[str, Any]]:
    """Convert exact replay re-emissions into trial result cards labeled replay_emulated."""
    cards: list[dict[str, Any]] = []
    for item in result.re_emitted:
        cards.append(
            {
                "ADAPTER_MODE": AdapterMode.REPLAY_EMULATED.value,
                "mode_label": f"ADAPTER_MODE={AdapterMode.REPLAY_EMULATED.value}",
                "event_type": CAPTURED_RESPONSE_EVENT_TYPE,
                "status": "re_emitted",
                "sequence_no": item["sequence_no"],
                "provider": item["provider"],
                "model": item["model"],
                "response": item["response"],
                "source_digest": item["source_digest"],
                "replay_mode": result.mode,
            }
        )
    return cards
