"""Paired no-repair control stub tests (RPR-006 start)."""

from __future__ import annotations

import pytest

from vulcan_continuum.repair import (
    CounterfactualPair,
    CounterfactualPairError,
    CounterfactualPairRegistry,
    RepairOutcomeClaim,
    accept_repair_outcome,
)


def test_counterfactual_pair_links_plan_to_control_trial() -> None:
    registry = CounterfactualPairRegistry()
    pair = registry.register(
        CounterfactualPair(
            treatment_plan_id="plan_patch_42",
            control_trial_id="trial_no_repair_42",
        )
    )
    assert pair.treatment_plan_id == "plan_patch_42"
    assert registry.control_trial_for_plan("plan_patch_42") == "trial_no_repair_42"


def test_uplift_claim_without_control_id_rejected() -> None:
    claim = RepairOutcomeClaim(
        treatment_plan_id="plan_patch_42",
        repair_success=True,
        claims_uplift=True,
        control_id=None,
    )
    with pytest.raises(CounterfactualPairError) as exc:
        accept_repair_outcome(claim)
    assert exc.value.reason == "missing_control_id"


def test_repair_success_without_uplift_allowed_without_control() -> None:
    claim = RepairOutcomeClaim(
        treatment_plan_id="plan_observe_1",
        repair_success=True,
        claims_uplift=False,
        control_id=None,
    )
    accepted = accept_repair_outcome(claim)
    assert accepted.repair_success is True


def test_uplift_claim_requires_registered_control_match() -> None:
    registry = CounterfactualPairRegistry()
    registry.register(
        CounterfactualPair(
            treatment_plan_id="plan_patch_42",
            control_trial_id="trial_no_repair_42",
        )
    )

    good = RepairOutcomeClaim(
        treatment_plan_id="plan_patch_42",
        repair_success=True,
        claims_uplift=True,
        control_id="trial_no_repair_42",
    )
    assert accept_repair_outcome(good, registry=registry).control_id == "trial_no_repair_42"

    bad = RepairOutcomeClaim(
        treatment_plan_id="plan_patch_42",
        repair_success=True,
        claims_uplift=True,
        control_id="trial_wrong_control",
    )
    with pytest.raises(CounterfactualPairError) as exc:
        accept_repair_outcome(bad, registry=registry)
    assert exc.value.reason == "control_mismatch"


def test_uplift_claim_requires_registry() -> None:
    claim = RepairOutcomeClaim(
        treatment_plan_id="plan_patch_42",
        repair_success=True,
        claims_uplift=True,
        control_id="trial_no_repair_42",
    )
    with pytest.raises(CounterfactualPairError) as exc:
        accept_repair_outcome(claim)
    assert exc.value.reason == "missing_registry"


def test_uplift_claim_rejects_fabricated_control_without_registry() -> None:
    claim = RepairOutcomeClaim(
        treatment_plan_id="plan_patch_42",
        repair_success=True,
        claims_uplift=True,
        control_id="trial_fabricated_control",
    )
    with pytest.raises(CounterfactualPairError) as exc:
        accept_repair_outcome(claim, registry=None)
    assert exc.value.reason == "missing_registry"


def test_uplift_claim_rejects_unregistered_plan() -> None:
    registry = CounterfactualPairRegistry()
    claim = RepairOutcomeClaim(
        treatment_plan_id="plan_unknown",
        repair_success=True,
        claims_uplift=True,
        control_id="trial_no_repair_42",
    )
    with pytest.raises(CounterfactualPairError) as exc:
        accept_repair_outcome(claim, registry=registry)
    assert exc.value.reason == "unregistered_pair"
