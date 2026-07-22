"""Wave-0 tick 28: HUM-010 wording guards and FOR-001..006 formal stubs."""

from __future__ import annotations

import pytest

from vulcan_continuum.formal import (
    AssuranceCase,
    CounterexampleRecord,
    FormalAnalysisLimitations,
    FormalLifecycleModel,
    LifecycleInvariantSpec,
    PolicyRule,
    RegressionFeasibility,
    build_default_lifecycle_model,
    refuse_model_proof_as_implementation_proof,
    register_counterexample_regression,
    require_assurance_case_linkage,
    require_explicit_formal_limitations,
    require_independent_lifecycle_model,
    require_minimum_lifecycle_coverage,
    require_policy_analysis,
)
from vulcan_continuum.formal.assurance_case import AssuranceCaseError
from vulcan_continuum.formal.counterexample_regression import CounterexampleRegressionError
from vulcan_continuum.formal.lifecycle_models import FormalModelError
from vulcan_continuum.formal.limitations import FormalLimitationsError
from vulcan_continuum.formal.policy_analysis import PolicyAnalysisError
from vulcan_continuum.human_factors import (
    HumanFactorsError,
    capabilities_from_adapter_mode,
    refuse_misleading_interface_wording,
)
from vulcan_continuum.reporting import (
    ContinuumReportCardError,
    build_trial_report_card,
    refuse_misleading_report_wording,
)


# --- HUM-010 ---


def test_hum010_allows_neutral_wording_for_recorded_mode() -> None:
    caps = capabilities_from_adapter_mode("recorded")
    result = refuse_misleading_interface_wording(
        "Recorded fixture evidence with limitations noted.",
        caps,
    )
    assert result["requirement_id"] == "HUM-010"
    assert result["qualified"] is False


def test_hum010_refuses_live_execution_wording_for_recorded() -> None:
    caps = capabilities_from_adapter_mode("recorded")
    with pytest.raises(HumanFactorsError, match="HUM-010"):
        refuse_misleading_interface_wording(
            "This trial used live execution against production.",
            caps,
        )


def test_hum010_refuses_exact_replay_wording_for_replay_emulated() -> None:
    caps = capabilities_from_adapter_mode("replay_emulated")
    with pytest.raises(HumanFactorsError, match="exact replay"):
        refuse_misleading_interface_wording(
            "Results were reproduced via exact replay of provider calls.",
            caps,
        )


def test_hum010_refuses_verified_repair_without_oracle() -> None:
    caps = capabilities_from_adapter_mode("live", repair_verified=False)
    with pytest.raises(HumanFactorsError, match="verified repair"):
        refuse_misleading_interface_wording(
            "The repair was verified and confirmed safe.",
            caps,
        )


def test_hum010_exact_replay_allowed_with_sealed_evidence() -> None:
    caps = capabilities_from_adapter_mode(
        "live",
        replay_mode="exact",
        sealed_evidence=True,
    )
    refuse_misleading_interface_wording(
        "Sealed bundle underwent exact replay validation.",
        caps,
    )


def test_hum010_report_card_wiring_refuses_misleading_summary() -> None:
    with pytest.raises(ContinuumReportCardError, match="HUM-010"):
        build_trial_report_card(
            trial_id="trial-hum010",
            run_id="run-hum010",
            trial_result_cards=[
                {"ADAPTER_MODE": "simulated", "status": "success"},
            ],
            human_readable_summary="Simulated run with live execution confirmed.",
        )


def test_hum010_report_card_wiring_allows_neutral_summary() -> None:
    report = build_trial_report_card(
        trial_id="trial-hum010-ok",
        run_id="run-hum010-ok",
        trial_result_cards=[
            {"ADAPTER_MODE": "simulated", "status": "success"},
        ],
        human_readable_summary="Simulated evidence only; not live execution.",
    )
    assert "HUM-010" in report["requirement_ids"]


def test_refuse_misleading_report_wording_standalone() -> None:
    with pytest.raises(ContinuumReportCardError, match="HUM-010"):
        refuse_misleading_report_wording(
            adapter_modes=["recorded"],
            ui_wording=["Verified repair completed successfully."],
        )


# --- FOR-001 / FOR-002 ---


def test_for001_requires_independent_model_artifact() -> None:
    model = build_default_lifecycle_model()
    result = require_independent_lifecycle_model(model)
    assert result["requirement_id"] == "FOR-001"
    assert result["invariant_count"] == 6


def test_for001_refuses_implementation_derived_invariant() -> None:
    base = build_default_lifecycle_model()
    bad_inv = base.invariants[0]
    with pytest.raises(FormalModelError, match="FOR-001"):
        LifecycleInvariantSpec(
            invariant_id=bad_inv.invariant_id,
            topic=bad_inv.topic,
            statement=bad_inv.statement,
            model_expression="impl:python_runtime.check()",
        )


def test_for002_requires_minimum_lifecycle_coverage() -> None:
    model = build_default_lifecycle_model()
    result = require_minimum_lifecycle_coverage(model)
    assert result["requirement_id"] == "FOR-002"
    assert len(result["topics_covered"]) == 6


def test_for002_refuses_incomplete_coverage() -> None:
    model = build_default_lifecycle_model()
    trimmed = FormalLifecycleModel(
        model_id=model.model_id,
        model_version=model.model_version,
        invariants=model.invariants[:2],
        source_artifact=model.source_artifact,
    )
    with pytest.raises(FormalModelError, match="FOR-002"):
        require_minimum_lifecycle_coverage(trimmed)


# --- FOR-003 ---


def test_for003_links_feasible_counterexample_to_regression() -> None:
    record = CounterexampleRecord(
        counterexample_id="cex-1",
        model_id="continuum-lifecycle-v1",
        invariant_id="for-auth-before-effect",
        trace=("state=running", "effect_without_auth"),
        feasibility=RegressionFeasibility.FEASIBLE,
        regression_case_id="reg-for-003-001",
    )
    result = register_counterexample_regression(record)
    assert result["linked"] is True
    assert result["regression_case_id"] == "reg-for-003-001"


def test_for003_refuses_pending_counterexample() -> None:
    with pytest.raises(CounterexampleRegressionError, match="FOR-003"):
        register_counterexample_regression(
            CounterexampleRecord(
                counterexample_id="cex-pending",
                model_id="m",
                invariant_id="inv",
                trace=("step",),
                feasibility=RegressionFeasibility.PENDING,
            )
        )


def test_for003_requires_infeasibility_reason() -> None:
    with pytest.raises(CounterexampleRegressionError, match="declare reason"):
        register_counterexample_regression(
            CounterexampleRecord(
                counterexample_id="cex-inf",
                model_id="m",
                invariant_id="inv",
                trace=("step",),
                feasibility=RegressionFeasibility.INFEASIBLE,
            )
        )


# --- FOR-004 ---


def test_for004_clean_policy_passes() -> None:
    report = require_policy_analysis(
        policy_version="pol-v1",
        rules=[
            PolicyRule(
                rule_id="r1",
                action="deny",
                scope="trial:scoped",
                condition="default",
            ),
        ],
        fail_on_findings=False,
    )
    assert "unreachable_rules" in report.checks_run


def test_for004_detects_conflicting_decisions() -> None:
    with pytest.raises(PolicyAnalysisError, match="FOR-004"):
        require_policy_analysis(
            policy_version="pol-v1",
            rules=[
                PolicyRule(
                    rule_id="allow-r",
                    action="allow",
                    scope="trial:1",
                    condition="x",
                ),
                PolicyRule(
                    rule_id="deny-r",
                    action="deny",
                    scope="trial:1",
                    condition="x",
                ),
            ],
        )


def test_for004_detects_privilege_expansion() -> None:
    with pytest.raises(PolicyAnalysisError, match="privilege_expansion"):
        require_policy_analysis(
            policy_version="pol-v1",
            rules=[
                PolicyRule(
                    rule_id="global-allow",
                    action="allow",
                    scope="global",
                    condition="always",
                ),
            ],
        )


# --- FOR-005 ---


def test_for005_assurance_case_linkage() -> None:
    case = AssuranceCase(
        case_id="ac-1",
        hazards=("unauthorized_sandbox_escape",),
        claims=("sandbox_isolation_holds",),
        arguments=("defense_in_depth",),
        evidence=("test://iso-014",),
        residual_risk=("unknown_kernel_paths",),
        owners=("security-team",),
    )
    result = require_assurance_case_linkage(case)
    assert result["case_id"] == "ac-1"
    assert "hazards" in result["links_present"]


def test_for005_refuses_missing_links() -> None:
    with pytest.raises(AssuranceCaseError, match="FOR-005"):
        require_assurance_case_linkage(
            {
                "case_id": "ac-bad",
                "hazards": ("h",),
                "claims": ("c",),
                "arguments": (),
                "evidence": ("e",),
                "residual_risk": ("r",),
                "owners": ("o",),
            }
        )


# --- FOR-006 ---


def test_for006_explicit_limitations() -> None:
    limits = FormalAnalysisLimitations(
        model_id="continuum-lifecycle-v1",
        limitations=("model abstracts provider latency",),
        environmental_assumptions=("single control plane",),
        proof_scope="model lifecycle transitions only",
    )
    result = require_explicit_formal_limitations(limits)
    assert result["proof_scope"] == "model lifecycle transitions only"


def test_for006_refuses_model_proof_as_implementation_proof() -> None:
    with pytest.raises(FormalLimitationsError, match="FOR-006"):
        refuse_model_proof_as_implementation_proof(
            "This formally verified implementation proves all behavior.",
            model_id="continuum-lifecycle-v1",
        )


@pytest.mark.parametrize(
    "claim",
    [
        "Model proof proves all implementation behavior",
        "This is a proof of all implementation behavior",
        "Model proves implementation behavior entirely",
        "proof covers all implementation paths",
        "This proves implementation correctness",
    ],
)
def test_for006_refuses_all_implementation_behavior_paraphrases(claim: str) -> None:
    with pytest.raises(FormalLimitationsError, match="FOR-006"):
        refuse_model_proof_as_implementation_proof(
            claim,
            model_id="continuum-lifecycle-v1",
        )


def test_for006_allows_bounded_model_claim() -> None:
    refuse_model_proof_as_implementation_proof(
        "Model proof covers lifecycle transitions under stated assumptions.",
        model_id="continuum-lifecycle-v1",
    )
