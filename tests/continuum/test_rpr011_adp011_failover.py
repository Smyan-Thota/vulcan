"""RPR-011 composed into ADP-011 provider failover."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.adapters.errors import ProviderFailoverError
from vulcan_continuum.harness import ContinuumTrialHarness, plan_provider_failover
from vulcan_continuum.harness.adapter_bridge import ProviderFailoverDecision
from vulcan_continuum.repair.operators import RiskTier
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import IsolationTier, TaskRiskProfile
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _intent() -> TrialIntent:
    return TrialIntent(
        trial_id="trial-failover-rpr011",
        population="unit",
        task_description="failover composition",
        run_kind=RunKind.EXECUTABLE,
        environment="test",
        oracle_id="stub-oracle",
        policy_version="pol-stub",
        analysis_plan_id="plan-stub",
    )


def _register_harness(tmp_path: Path) -> ContinuumTrialHarness:
    return ContinuumTrialHarness.register(
        intent=_intent(),
        registry=TrialIdRegistry(),
        run_id="run-failover-rpr011",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
    )


def test_plan_provider_failover_composes_rpr011_switch() -> None:
    decision = plan_provider_failover(
        current_branch_id="branch-a",
        from_provider="openai",
        to_provider="anthropic",
        reason="rate limit",
        estimated_cost_units=2.5,
        risk_tier=RiskTier.NUDGE,
    )
    assert isinstance(decision, ProviderFailoverDecision)
    assert decision.new_treatment_branch_id != decision.prior_branch_id
    assert decision.intervention_switch.estimated_cost_units == 2.5
    assert decision.intervention_switch.requirement_id == "RPR-011"
    payload = decision.to_payload()
    assert payload["failover_is_distinct_intervention"] is True
    assert "RPR-011" in payload["requirement_ids"]
    assert "ADP-011" in payload["requirement_ids"]
    assert payload["intervention_switch"]["counterfactual_branch_id"] == (
        decision.new_treatment_branch_id
    )


def test_harness_failover_emits_rpr011_intervention(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    prior = harness.treatment_branch_id
    decision = harness.apply_provider_failover(
        from_provider="openai",
        to_provider="anthropic",
        reason="provider outage",
        estimated_cost_units=1.0,
    )
    assert decision.prior_branch_id == prior
    assert harness.treatment_branch_id == decision.new_treatment_branch_id
    assert decision.intervention_switch.from_provider == "openai"
    assert harness.evidence_log is not None
    events = [
        r
        for r in harness.evidence_log.records
        if r.envelope.event_type == "adapter.provider.failover"
    ]
    assert len(events) == 1
    payload = events[0].envelope.payload
    assert payload["silent_continuation"] is False
    assert payload["failover_is_distinct_intervention"] is True
    assert "RPR-011" in payload["requirement_ids"]


def test_failover_still_refuses_silent_continuation(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    with pytest.raises(ProviderFailoverError, match="silently continue"):
        harness.apply_provider_failover(
            from_provider="a",
            to_provider="b",
            reason="x",
            silent_continuation=True,
        )
