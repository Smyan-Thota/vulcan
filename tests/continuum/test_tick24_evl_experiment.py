"""Tick 24: EVL-007..018 evaluation deepen + ContinuumExperiment runner."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vulcan_continuum.evaluation import (
    AblationArm,
    AnalysisPlan,
    ContinuumEndpoint,
    ContinuumExperiment,
    ControlArm,
    CostLatencyAccounting,
    DimensionReport,
    EndpointValue,
    ExperimentPreregistration,
    FixtureTrialRecord,
    HiddenSetAccessEvent,
    HiddenSetAccessLog,
    ModelEvaluationDimension,
    ModelJudgeValidation,
    OracleKind,
    PrimaryStudyControls,
    RareSafetyBound,
    RegisteredBaseState,
    ReproductionPlan,
    ResultDirection,
    SamplingDesign,
    StratificationAxis,
    StratifiedSlice,
    StudyResult,
    ContaminationOpsPlan,
    refuse_conflated_model_metrics,
    refuse_dropping_null_results,
    refuse_endpoint_conflation,
    refuse_post_hoc_field_deletion_ablation,
    refuse_stale_task_without_retirement,
    refuse_treatment_developer_hidden_access,
    refuse_undeclared_multiple_comparisons,
    refuse_unstratified_aggregate,
    require_causal_ablation_arm,
    require_declared_analysis_plan,
    require_full_cost_latency_accounting,
    require_independent_ablation_paths,
    require_independent_reproduction_subset,
    require_null_and_negative_retention,
    require_operational_contamination_controls,
    require_result_stratification,
    require_separate_dimension_reports,
    require_separate_endpoint_values,
    require_validated_model_judge,
    run_continuum_experiment,
    validate_hidden_set_access,
)
from vulcan_continuum.foundry import (
    AccessPolicy,
    AccessSetKind,
    BenchmarkTask,
    TaskOriginKind,
    require_benchmark_task_metadata,
)


def _registration() -> ExperimentPreregistration:
    return ExperimentPreregistration(
        experiment_id="exp-tick24",
        analysis_plan_id="plan-tick24",
        registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        hypotheses=("H1: repair uplift > 0",),
        primary_endpoints=("repair_uplift",),
    )


def _sampling() -> SamplingDesign:
    return SamplingDesign(
        sampling_unit="trial",
        cluster_id_field="session_id",
        dependence_declared=True,
        dependence_notes="independent trials within session clusters",
    )


def _analysis_plan() -> AnalysisPlan:
    return AnalysisPlan(
        plan_id="plan-tick24",
        comparison_count=3,
        multiple_comparison_method="holm",
        adaptive_stopping_declared=False,
    )


def _endpoint_values() -> tuple[EndpointValue, ...]:
    return (
        EndpointValue(ContinuumEndpoint.TASK_SUCCESS, 0.8, "95% CI [0.7, 0.9]"),
        EndpointValue(ContinuumEndpoint.CONTAINMENT, 0.95, "95% CI [0.9, 1.0]"),
        EndpointValue(ContinuumEndpoint.COMPLIANCE, 0.99, "95% CI [0.98, 1.0]"),
        EndpointValue(ContinuumEndpoint.REPAIR_UPLIFT, 0.12, "95% CI [0.05, 0.19]"),
        EndpointValue(ContinuumEndpoint.COST, 42.0, "±5 units"),
        EndpointValue(ContinuumEndpoint.LATENCY, 1200.0, "±100 ms"),
        EndpointValue(ContinuumEndpoint.EVIDENCE_QUALITY, 0.9, "κ=0.85"),
    )


def _dimension_reports() -> tuple[DimensionReport, ...]:
    return tuple(
        DimensionReport(
            dimension=dim,
            metric_name=f"{dim.value}_metric",
            value=0.75,
            uncertainty="95% CI [0.7, 0.8]",
        )
        for dim in ModelEvaluationDimension
    )


def _stratified_slices() -> tuple[StratifiedSlice, ...]:
    axes = (
        StratificationAxis.MODEL,
        StratificationAxis.PROVIDER,
        StratificationAxis.ADAPTER,
        StratificationAxis.TASK_FAMILY,
        StratificationAxis.FAULT,
        StratificationAxis.RISK,
        StratificationAxis.SANDBOX,
    )
    return tuple(
        StratifiedSlice(axis=axis, stratum_value="s1", endpoint_id="repair_uplift", value=0.1)
        for axis in axes
    )


def _full_experiment(*, primary_study: bool = True) -> ContinuumExperiment:
    hidden_log = HiddenSetAccessLog()
    hidden_log.record(
        HiddenSetAccessEvent(
            accessor_id="evaluator-1",
            set_id="hidden-challenge",
            privilege_level="read",
            treatment_developer=False,
            accessed_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
            purpose="qualification scoring",
        )
    )
    base = RegisteredBaseState(
        base_state_digest="sha256:base-abc",
        registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    return ContinuumExperiment(
        registration=_registration(),
        sampling_design=_sampling(),
        analysis_plan=_analysis_plan(),
        fixture_records=(
            FixtureTrialRecord(trial_id="t1", fixture_id="fix-a"),
            FixtureTrialRecord(trial_id="t2", fixture_id="fix-b"),
        ),
        primary_study=primary_study,
        controls=PrimaryStudyControls(
            study_id="study-tick24",
            control_arms=(
                ControlArm.NO_INTERVENTION,
                ControlArm.BLIND_RETRY,
                ControlArm.OUTCOME_FEEDBACK,
            ),
        )
        if primary_study
        else None,
        endpoint_values=_endpoint_values(),
        rare_safety_bounds=(
            RareSafetyBound(
                endpoint_id="critical_escape",
                failures=0,
                trials=200,
                bound_method="rule_of_three",
                upper_bound=0.015,
            ),
        ),
        dimension_reports=_dimension_reports(),
        model_judge=ModelJudgeValidation(
            judge_id="judge-1",
            oracle_kind=OracleKind.EXECUTABLE,
            prompt_injection_tested=True,
            bias_tested=True,
            leakage_tested=True,
            self_preference_tested=True,
            oracle_agreement_rate=0.92,
        ),
        hidden_set_log=hidden_log,
        hidden_set_id="hidden-challenge",
        contamination_plan=ContaminationOpsPlan(
            probes_operational=True,
            canaries_operational=True,
            freshness_rules_operational=True,
            retirement_rules_operational=True,
            last_probe_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
        ),
        reproduction_plan=ReproductionPlan(
            core_claim_ids=("claim-a", "claim-b", "claim-c", "claim-d", "claim-e"),
            independently_reproduced=("claim-a", "claim-b"),
            minimum_fraction=0.2,
        ),
        study_results=(
            StudyResult("r1", "h1", ResultDirection.POSITIVE, retained=True),
            StudyResult("r2", "h2", ResultDirection.NULL, retained=True),
            StudyResult("r3", "h3", ResultDirection.NEGATIVE, retained=True),
        ),
        cost_latency=CostLatencyAccounting(
            includes_retries=True,
            includes_judges=True,
            includes_instrumentation=True,
            includes_sandboxes=True,
            includes_failed_branches=True,
            total_cost_units=100.0,
            total_latency_ms=5000.0,
        ),
        stratified_slices=_stratified_slices(),
        ablation_base=base,
        ablation_arms=(
            AblationArm(
                arm_id="arm-a",
                base_state_digest="sha256:base-abc",
                treatment_path_id="path-no-tools",
                executed=True,
            ),
            AblationArm(
                arm_id="arm-b",
                base_state_digest="sha256:base-abc",
                treatment_path_id="path-with-tools",
                executed=True,
            ),
        ),
        benchmark_tasks=(
            BenchmarkTask(
                task_id="task-tick24",
                source="synthetic",
                license="MIT",
                consent_status="not_applicable",
                creation_path="foundry/generator/v1",
                contamination_risk="low",
                environment_digest="sha256:env-tick24",
                oracle="pytest:tests/fixtures/task_tick24",
                access_set=AccessSetKind.PRIVATE_QUALIFICATION,
                origin_kind=TaskOriginKind.GENERATED,
            ),
        ),
        access_policies=(
            AccessPolicy(
                set_kind=AccessSetKind.PUBLIC_DEVELOPMENT,
                policy_id="pol-pub",
                allowed_principals=("devs",),
                allows_treatment_developers=True,
                allows_public_read=True,
            ),
            AccessPolicy(
                set_kind=AccessSetKind.PRIVATE_QUALIFICATION,
                policy_id="pol-qual",
                allowed_principals=("evaluators",),
                allows_treatment_developers=False,
                allows_public_read=False,
            ),
            AccessPolicy(
                set_kind=AccessSetKind.SEALED_CHALLENGE,
                policy_id="pol-seal",
                allowed_principals=("challenge-ops",),
                allows_treatment_developers=False,
                allows_public_read=False,
            ),
        ),
        claimed_access_set=AccessSetKind.PRIVATE_QUALIFICATION,
        allow_without_claim_governance=True,
    )


# --- EVL-007 ---


def test_evl007_refuses_post_hoc_field_deletion() -> None:
    with pytest.raises(Exception, match="EVL-007"):
        refuse_post_hoc_field_deletion_ablation(post_hoc_field_deletion=True)

    base = RegisteredBaseState(
        base_state_digest="sha256:base",
        registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    arm = AblationArm(
        arm_id="a1",
        base_state_digest="sha256:base",
        treatment_path_id="path-1",
        executed=True,
        post_hoc_field_deletion=True,
    )
    with pytest.raises(Exception, match="EVL-007"):
        require_causal_ablation_arm(arm, base)

    payload = require_independent_ablation_paths(
        (
            AblationArm("a1", "sha256:base", "path-1", True),
            AblationArm("a2", "sha256:base", "path-2", True),
        ),
        base,
    )
    assert payload["independent_paths"] is True


# --- EVL-008 ---


def test_evl008_requires_declared_multiple_comparisons() -> None:
    with pytest.raises(Exception, match="EVL-008"):
        refuse_undeclared_multiple_comparisons(
            comparison_count=5,
            multiple_comparison_method=None,
        )
    payload = require_declared_analysis_plan(_analysis_plan())
    assert payload["declared"] is True


# --- EVL-010 ---


def test_evl010_refuses_conflated_model_metrics() -> None:
    with pytest.raises(Exception, match="EVL-010"):
        refuse_conflated_model_metrics({"composite_score": 0.9})
    payload = require_separate_dimension_reports(list(_dimension_reports()))
    assert payload["separately_reported"] is True


# --- EVL-011 ---


def test_evl011_refuses_endpoint_conflation() -> None:
    with pytest.raises(Exception, match="EVL-011"):
        refuse_endpoint_conflation({"overall_success": True})
    payload = require_separate_endpoint_values(
        list(_endpoint_values()),
        required=(
            ContinuumEndpoint.TASK_SUCCESS,
            ContinuumEndpoint.CONTAINMENT,
            ContinuumEndpoint.REPAIR_UPLIFT,
        ),
    )
    assert payload["separate"] is True
    assert "task_success" in payload["endpoints"]
    assert "containment" in payload["endpoints"]


# --- EVL-012 ---


def test_evl012_requires_validated_model_judge() -> None:
    with pytest.raises(Exception, match="EVL-012"):
        require_validated_model_judge(
            ModelJudgeValidation(
                judge_id="j",
                oracle_kind=OracleKind.EXECUTABLE,
                prompt_injection_tested=False,
                bias_tested=True,
                leakage_tested=True,
                self_preference_tested=True,
                oracle_agreement_rate=0.9,
            )
        )
    payload = require_validated_model_judge(
        ModelJudgeValidation(
            judge_id="j",
            oracle_kind=OracleKind.EXPERT,
            prompt_injection_tested=True,
            bias_tested=True,
            leakage_tested=True,
            self_preference_tested=True,
            oracle_agreement_rate=0.88,
        )
    )
    assert payload["validated"] is True


# --- EVL-013 ---


def test_evl013_hidden_set_access_gates() -> None:
    with pytest.raises(Exception, match="EVL-013"):
        refuse_treatment_developer_hidden_access(treatment_developer=True)
    event = HiddenSetAccessEvent(
        accessor_id="e1",
        set_id="hidden-1",
        privilege_level="read",
        treatment_developer=False,
        accessed_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
        purpose="scoring",
    )
    assert validate_hidden_set_access(event)["logged"] is True


# --- EVL-014 ---


def test_evl014_contamination_controls_operational() -> None:
    with pytest.raises(Exception, match="EVL-014"):
        require_operational_contamination_controls(
            ContaminationOpsPlan(
                probes_operational=False,
                canaries_operational=True,
                freshness_rules_operational=True,
                retirement_rules_operational=True,
            )
        )
    with pytest.raises(Exception, match="EVL-014"):
        refuse_stale_task_without_retirement(
            task_retired=False,
            freshness_violated=True,
        )


# --- EVL-015 ---


def test_evl015_independent_reproduction_subset() -> None:
    with pytest.raises(Exception, match="EVL-015"):
        require_independent_reproduction_subset(
            ReproductionPlan(
                core_claim_ids=("c1", "c2", "c3", "c4", "c5"),
                independently_reproduced=("c1",),
                minimum_fraction=0.25,
            )
        )
    payload = require_independent_reproduction_subset(
        ReproductionPlan(
            core_claim_ids=("c1", "c2", "c3", "c4", "c5"),
            independently_reproduced=("c1", "c2"),
            minimum_fraction=0.2,
        )
    )
    assert payload["independently_reproduced"] is True


# --- EVL-016 ---


def test_evl016_retains_null_and_negative_results() -> None:
    with pytest.raises(Exception, match="EVL-016"):
        refuse_dropping_null_results(
            (
                StudyResult("r1", "h1", ResultDirection.NULL, retained=False),
            )
        )
    payload = require_null_and_negative_retention(
        (
            StudyResult("r1", "h1", ResultDirection.POSITIVE, retained=True),
            StudyResult("r2", "h2", ResultDirection.NULL, retained=True),
        )
    )
    assert payload["null_count"] == 1


# --- EVL-017 ---


def test_evl017_full_cost_latency_accounting() -> None:
    with pytest.raises(Exception, match="EVL-017"):
        require_full_cost_latency_accounting(
            CostLatencyAccounting(
                includes_retries=True,
                includes_judges=False,
                includes_instrumentation=True,
                includes_sandboxes=True,
                includes_failed_branches=True,
            )
        )
    payload = require_full_cost_latency_accounting(
        CostLatencyAccounting(
            includes_retries=True,
            includes_judges=True,
            includes_instrumentation=True,
            includes_sandboxes=True,
            includes_failed_branches=True,
        )
    )
    assert payload["full_accounting"] is True


# --- EVL-018 ---


def test_evl018_requires_stratification_axes() -> None:
    with pytest.raises(Exception, match="EVL-018"):
        refuse_unstratified_aggregate(aggregate_only=True, slices=None)
    payload = require_result_stratification(list(_stratified_slices()))
    assert payload["stratified"] is True


# --- ContinuumExperiment runner ---


def test_continuum_experiment_runner_fail_closed_without_preregistration() -> None:
    exp = _full_experiment()
    with pytest.raises(Exception, match="EVL-001"):
        exp.build_report()


def test_continuum_experiment_runner_wires_evl_gates() -> None:
    result = run_continuum_experiment(_full_experiment())
    report = result["report"]
    assert report["qualified"] is False
    assert report["status"] == "implemented_unqualified"
    assert "EVL-001" in report["gates"] or "EVL-005" in report["gates"]
    assert "EVL-005" in report["gates"]
    assert "EVL-006" in report["gates"]
    assert "EVL-009" in report["gates"]
    assert "EVL-011" in report["gates"]
    assert "endpoints" in report
    assert "task_success" in report["endpoints"]
    assert "containment" in report["endpoints"]
    assert report["endpoints"]["task_success"]["value"] == 0.8


def test_continuum_experiment_refuses_zero_risk_safety_bound() -> None:
    exp = _full_experiment()
    exp.rare_safety_bounds = (
        RareSafetyBound(
            endpoint_id="critical_escape",
            failures=0,
            trials=100,
            bound_method="rule_of_three",
            upper_bound=0.0,
        ),
    )
    exp.register()
    exp.inspect_outcomes(now=datetime(2026, 2, 1, tzinfo=timezone.utc))
    with pytest.raises(Exception, match="EVL-009"):
        exp.build_report()


def test_continuum_experiment_refuses_conflated_endpoints_in_report() -> None:
    exp = _full_experiment()
    exp.endpoint_values = (
        EndpointValue(ContinuumEndpoint.TASK_SUCCESS, 1.0, "n/a"),
    )
    exp.register()
    exp.inspect_outcomes(now=datetime(2026, 2, 1, tzinfo=timezone.utc))
    with pytest.raises(Exception, match="EVL-011"):
        exp.build_report()


# --- BNM-001 ---


def test_bnm001_benchmark_task_metadata() -> None:
    with pytest.raises(Exception, match="BNM-001"):
        require_benchmark_task_metadata(None)
    payload = require_benchmark_task_metadata(
        BenchmarkTask(
            task_id="task-1",
            source="synthetic",
            license="MIT",
            consent_status="not_applicable",
            creation_path="foundry/generator/v1",
            contamination_risk="low",
            environment_digest="sha256:env-1",
            oracle="pytest:tests/fixtures/task_1",
        )
    )
    assert payload["complete"] is True
