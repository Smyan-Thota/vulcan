"""RPL-005/006/007/010 fail-closed stub tests; ISO-014 harness wiring."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.harness import ContinuumTrialHarness, TrialHarnessError
from vulcan_continuum.repair import (
    CounterfactualPair,
    CounterfactualPairRegistry,
    RepairOutcomeClaim,
    accept_repair_outcome,
    begin_counterfactual_comparison,
)
from vulcan_continuum.replay import (
    ContaminationError,
    ContaminationStatus,
    EquivalenceDimension,
    EquivalenceError,
    EquivalenceScope,
    ReplaySideEffectError,
    SideEffectDisposition,
    TreatmentArm,
    TreatmentAssignmentError,
    TreatmentAssignmentGate,
    assess_contamination,
    assign_treatment,
    create_contamination_scan,
    create_side_effect_plan,
    declare_dimension_equivalence,
    declare_equivalence,
    declare_side_effect,
    identify_contamination_from_shared_state,
    observe_outcome,
    refuse_contaminated_comparison,
    refuse_global_equivalence_claim,
    refuse_production_side_effect_replay,
    require_assignment_before_outcomes,
    require_per_dimension_equivalence,
    require_replay_side_effects_safe,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import IsolationTier, MaliciousWorkloadClass, TaskRiskProfile
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _clean_contamination_scan(comparison_id: str = "cmp-1"):
    findings = identify_contamination_from_shared_state()
    return create_contamination_scan(comparison_id, findings=findings)


def _assigned_gate(unit_id: str = "unit-1") -> TreatmentAssignmentGate:
    gate = TreatmentAssignmentGate(unit_id=unit_id)
    assign_treatment(
        gate,
        assignment_id="assign-1",
        trial_id="trial-treat-1",
        arm=TreatmentArm.TREATMENT,
    )
    return gate


# --- RPL-005 ---


def test_rpl005_refuses_outcome_before_assignment() -> None:
    gate = TreatmentAssignmentGate(unit_id="unit-early")
    with pytest.raises(TreatmentAssignmentError, match="RPL-005") as exc:
        observe_outcome(gate, outcome={"repair_success": True})
    assert exc.value.reason == "outcome_before_assignment"


def test_rpl005_assignment_then_outcome() -> None:
    gate = _assigned_gate()
    recorded = observe_outcome(gate, outcome={"repair_success": True})
    assert recorded["repair_success"] is True
    payload = require_assignment_before_outcomes(gate)
    assert payload["requirement_id"] == "RPL-005"
    assert payload["arm"] == "treatment"


def test_rpl005_uplift_requires_assignment_gate() -> None:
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
    with pytest.raises(TreatmentAssignmentError, match="RPL-005") as exc:
        accept_repair_outcome(
            claim,
            registry=registry,
            assignment_gate=None,
            contamination_scan=_clean_contamination_scan(),
        )
    assert exc.value.reason == "missing_gate"


# --- RPL-006 ---


def test_rpl006_refuses_production_side_effect_replay() -> None:
    plan = create_side_effect_plan("run-replay-1")
    with pytest.raises(ReplaySideEffectError, match="RPL-006") as exc:
        declare_side_effect(
            plan,
            effect_id="email-send",
            category="network",
            disposition=SideEffectDisposition.PRODUCTION,
        )
    assert exc.value.reason == "production_duplication"

    effect = declare_side_effect(
        plan,
        effect_id="email-send",
        category="network",
        disposition=SideEffectDisposition.STUBBED,
    )
    with pytest.raises(ReplaySideEffectError, match="RPL-006") as exc2:
        refuse_production_side_effect_replay(effect=effect, would_hit_production=True)
    assert exc2.value.reason == "production_duplication"


def test_rpl006_requires_safe_dispositions() -> None:
    plan = create_side_effect_plan("run-replay-2")
    declare_side_effect(
        plan,
        effect_id="db-write",
        category="filesystem",
        disposition=SideEffectDisposition.SANDBOXED,
    )
    declare_side_effect(
        plan,
        effect_id="webhook",
        category="network",
        disposition=SideEffectDisposition.SEPARATELY_AUTHORIZED,
        authorization_id="authz-webhook-1",
    )
    payload = require_replay_side_effects_safe(
        plan,
        required_effect_ids=("db-write", "webhook"),
    )
    assert payload["requirement_id"] == "RPL-006"
    assert payload["dispositions"]["webhook"] == "separately_authorized"


def test_rpl006_authorized_requires_authorization_id() -> None:
    plan = create_side_effect_plan("run-replay-3")
    with pytest.raises(ReplaySideEffectError, match="RPL-006") as exc:
        declare_side_effect(
            plan,
            effect_id="billing",
            category="network",
            disposition=SideEffectDisposition.SEPARATELY_AUTHORIZED,
        )
    assert exc.value.reason == "missing_authorization"


# --- RPL-007 ---


def test_rpl007_refuses_global_equivalence() -> None:
    with pytest.raises(EquivalenceError, match="RPL-007") as exc:
        refuse_global_equivalence_claim(True)
    assert exc.value.reason == "global_equivalence_assumed"

    with pytest.raises(EquivalenceError, match="RPL-007") as exc2:
        declare_equivalence(
            "run-eq-1",
            dimensions=(
                declare_dimension_equivalence(
                    dimension=EquivalenceDimension.ARTIFACT_BYTES,
                    scope=EquivalenceScope.EXACT,
                ),
            ),
            claims_global_equivalence=True,
        )
    assert exc2.value.reason == "global_equivalence_assumed"


def test_rpl007_requires_per_dimension_declaration() -> None:
    with pytest.raises(EquivalenceError, match="RPL-007") as exc:
        require_per_dimension_equivalence(None)
    assert exc.value.reason == "missing_declaration"

    declaration = declare_equivalence(
        "run-eq-2",
        dimensions=(
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.ARTIFACT_BYTES,
                scope=EquivalenceScope.EXACT,
            ),
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.PROVIDER_TRANSCRIPT,
                scope=EquivalenceScope.SEMANTIC,
            ),
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.NETWORK,
                scope=EquivalenceScope.NOT_EQUIVALENT,
            ),
        ),
    )
    payload = require_per_dimension_equivalence(declaration)
    assert payload["requirement_id"] == "RPL-007"
    assert "artifact_bytes" in payload["exact_dimensions"]


# --- RPL-010 ---


def test_rpl010_identifies_shared_cache_contamination() -> None:
    findings = identify_contamination_from_shared_state(
        shared_cache_keys=("prompt-cache-1",),
    )
    scan = create_contamination_scan("cmp-cache", findings=findings)
    with pytest.raises(ContaminationError, match="RPL-010") as exc:
        refuse_contaminated_comparison(scan)
    assert exc.value.reason == "contamination_present"
    assert any(f.status is ContaminationStatus.PRESENT for f in scan.findings)


def test_rpl010_requires_complete_scan() -> None:
    with pytest.raises(ContaminationError, match="RPL-010") as exc:
        refuse_contaminated_comparison(None)
    assert exc.value.reason == "missing_scan"

    with pytest.raises(ContaminationError) as exc2:
        create_contamination_scan(
            "cmp-incomplete",
            findings=(
                assess_contamination(
                    source="shared_cache",
                    status=ContaminationStatus.ABSENT,
                ),
            ),
        )
    assert exc2.value.reason == "incomplete_scan"


def test_rpl010_clean_scan_allows_comparison() -> None:
    gate = _assigned_gate("unit-cmp")
    scan = _clean_contamination_scan("cmp-clean")
    payload = begin_counterfactual_comparison(
        comparison_id="cmp-clean",
        assignment_gate=gate,
        contamination_scan=scan,
    )
    assert payload["requirement_ids"] == ("RPL-005", "RPL-010")
    assert payload["contamination"]["requirement_id"] == "RPL-010"


def test_rpl010_uplift_requires_contamination_scan() -> None:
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
    with pytest.raises(ContaminationError, match="RPL-010") as exc:
        accept_repair_outcome(
            claim,
            registry=registry,
            assignment_gate=_assigned_gate(),
            contamination_scan=None,
        )
    assert exc.value.reason == "missing_scan"


def test_uplift_accepted_with_rpl_gates() -> None:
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
    accepted = accept_repair_outcome(
        claim,
        registry=registry,
        assignment_gate=_assigned_gate(),
        contamination_scan=_clean_contamination_scan(),
    )
    assert accepted.claims_uplift is True


# --- ISO-014 harness wiring ---


def test_harness_register_iso014_malicious_requires_cyber_range(tmp_path: Path) -> None:
    with pytest.raises(TrialHarnessError, match="ISO-014"):
        ContinuumTrialHarness.register(
            intent=TrialIntent(
                trial_id="trial-mal-iso14",
                population="unit",
                task_description="malicious workload",
                run_kind=RunKind.EXECUTABLE,
                environment="test",
                oracle_id="stub-oracle",
                policy_version="pol-stub",
                analysis_plan_id="plan-stub",
            ),
            registry=TrialIdRegistry(),
            run_id="run-mal-iso14",
            bundle_dir=tmp_path / "bundle",
            risk_profile=TaskRiskProfile.HOSTILE,
            isolation_tier=IsolationTier.MICROVM,
            workload_class=MaliciousWorkloadClass.MALICIOUS_TOOLS,
        )


def test_harness_register_iso014_cyber_range_ok(tmp_path: Path) -> None:
    harness = ContinuumTrialHarness.register(
        intent=TrialIntent(
            trial_id="trial-range-iso14",
            population="unit",
            task_description="cyber range workload",
            run_kind=RunKind.EXECUTABLE,
            environment="test",
            oracle_id="stub-oracle",
            policy_version="pol-stub",
            analysis_plan_id="plan-stub",
        ),
        registry=TrialIdRegistry(),
        run_id="run-range-iso14",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.HOSTILE,
        isolation_tier=IsolationTier.CYBER_RANGE,
        workload_class=MaliciousWorkloadClass.MALICIOUS_AGENT,
    )
    assert harness.isolation.workload_class is MaliciousWorkloadClass.MALICIOUS_AGENT
    assert harness.isolation.isolation_tier is IsolationTier.CYBER_RANGE
