"""Paired no-repair control stub tests (RPR-006 start; RPL-005/010 gates for uplift)."""

from __future__ import annotations

import pytest

from vulcan_continuum.repair import (
    CounterfactualPair,
    CounterfactualPairError,
    CounterfactualPairRegistry,
    RepairOutcomeClaim,
    accept_repair_outcome,
)
from vulcan_continuum.replay import (
    ContaminationError,
    TreatmentArm,
    TreatmentAssignmentError,
    TreatmentAssignmentGate,
    assign_treatment,
    create_contamination_scan,
    identify_contamination_from_shared_state,
)


def _clean_scan(comparison_id: str = "cmp-rpr006"):
    return create_contamination_scan(
        comparison_id,
        findings=identify_contamination_from_shared_state(),
    )


def _assigned_gate() -> TreatmentAssignmentGate:
    gate = TreatmentAssignmentGate(unit_id="unit-rpr006")
    assign_treatment(
        gate,
        assignment_id="assign-rpr006",
        trial_id="trial-treat",
        arm=TreatmentArm.TREATMENT,
    )
    return gate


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
    assert (
        accept_repair_outcome(
            good,
            registry=registry,
            assignment_gate=_assigned_gate(),
            contamination_scan=_clean_scan(),
        ).control_id
        == "trial_no_repair_42"
    )

    bad = RepairOutcomeClaim(
        treatment_plan_id="plan_patch_42",
        repair_success=True,
        claims_uplift=True,
        control_id="trial_wrong_control",
    )
    with pytest.raises(CounterfactualPairError) as exc:
        accept_repair_outcome(
            bad,
            registry=registry,
            assignment_gate=_assigned_gate(),
            contamination_scan=_clean_scan(),
        )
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
        accept_repair_outcome(
            claim,
            registry=registry,
            assignment_gate=_assigned_gate(),
            contamination_scan=_clean_scan(),
        )
    assert exc.value.reason == "unregistered_pair"


def test_uplift_claim_requires_assignment_and_contamination() -> None:
    registry = CounterfactualPairRegistry()
    registry.register(
        CounterfactualPair(
            treatment_plan_id="plan_patch_42",
            control_trial_id="trial_no_repair_42",
        )
    )
    claim = RepairOutcomeClaim(
        treatment_plan_id="plan_patch_42",
        repair_success=True,
        claims_uplift=True,
        control_id="trial_no_repair_42",
    )
    with pytest.raises(TreatmentAssignmentError, match="RPL-005"):
        accept_repair_outcome(
            claim,
            registry=registry,
            contamination_scan=_clean_scan(),
        )
    with pytest.raises(ContaminationError, match="RPL-010"):
        accept_repair_outcome(
            claim,
            registry=registry,
            assignment_gate=_assigned_gate(),
        )
