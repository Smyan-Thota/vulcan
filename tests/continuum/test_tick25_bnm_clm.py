"""Tick 25: BNM-002..009, CLM-005/006/008/009, ContinuumExperiment BNM wiring, RUN stubs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from vulcan_continuum.claim_corrections import (
    AppendOnlyCorrectionLog,
    ClaimCorrectionError,
    ClaimCorrectionRecord,
    CorrectionKind,
    append_public_correction,
    require_append_only_corrections,
)
from vulcan_continuum.claim_dependencies import (
    ClaimDependencyError,
    DependencyChangeDisposition,
    apply_material_dependency_change,
    refuse_new_results_under_stale_claim,
    require_dependency_change_handled,
)
from vulcan_continuum.claims import Claim, ClaimRegistry, ClaimStatus
from vulcan_continuum.emergency_exceptions import (
    ClaimStrength,
    EmergencyException,
    EmergencyExceptionError,
    is_expired,
    refuse_stronger_than_evidence,
    require_emergency_exception_bounds,
    require_exceptions_auto_expire,
)
from vulcan_continuum.evaluation import ContinuumExperiment, ContinuumExperimentError
from vulcan_continuum.evaluation.analysis_plan import AnalysisPlan
from vulcan_continuum.evaluation.endpoints import ContinuumEndpoint, EndpointValue
from vulcan_continuum.evaluation.fixture_independence import FixtureTrialRecord
from vulcan_continuum.evaluation.preregistration import ExperimentPreregistration
from vulcan_continuum.evaluation.safety_bounds import RareSafetyBound
from vulcan_continuum.evaluation.sampling import SamplingDesign
from vulcan_continuum.foundry import (
    AccessPolicy,
    AccessSetKind,
    BenchmarkHealthReport,
    BenchmarkTask,
    CompoundFault,
    CompoundInteraction,
    EnvironmentReconstruction,
    FaultInjection,
    HealthDimension,
    HealthSignal,
    MetamorphicRelation,
    MinimizationRecord,
    OutcomeExpectation,
    ReconstructionCheck,
    ReconstructionResult,
    SystemBoundary,
    TaskOriginKind,
    TaskOriginRecord,
    refuse_injection_label_in_evidence,
    refuse_lossy_minimization,
    refuse_task_access_set_mixing,
    require_benchmark_health_tracking,
    require_compound_fault_coverage,
    require_distinguishable_task_origins,
    require_environment_reconstruction,
    require_metamorphic_relations,
    require_multi_boundary_fault_injection,
    require_preserving_minimization,
    require_separate_access_policies,
)
from vulcan_continuum.runtime import (
    DerivedRunIdentity,
    DerivedRunKind,
    FailoverEvent,
    FailoverEventKind,
    PrivilegedActionRecord,
    SealedRunStore,
    refuse_untracked_privileged_action,
    require_derived_run_identity,
    require_failover_action_tracking,
    require_sealed_run_immutability,
    seal_run_payload,
)
from vulcan_continuum.trial_visibility import (
    TrialVisibilityError,
    VisibleTrialRecord,
    VisibleTrialStatus,
    refuse_silent_exclusion,
    require_visible_non_success_trials,
)


def _claim(**overrides: object) -> Claim:
    base = {
        "claim_id": "CLM-TICK25",
        "version": "1.0.0",
        "population": "synthetic",
        "intervention": "detector",
        "comparator": "control",
        "outcome": "recall",
        "environment": "ci",
        "uncertainty": "wilson",
        "exclusions": [],
        "expiration": datetime(2099, 1, 1, tzinfo=timezone.utc),
        "status": ClaimStatus.ACTIVE,
        "time_horizon": "7d",
        "versions": {"detector": "1"},
    }
    base.update(overrides)
    return Claim(**base)


def _access_policies() -> tuple[AccessPolicy, ...]:
    return (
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
    )


def _task(*, task_id: str = "task-1") -> BenchmarkTask:
    return BenchmarkTask(
        task_id=task_id,
        source="synthetic",
        license="MIT",
        consent_status="n/a",
        creation_path="foundry/v1",
        contamination_risk="low",
        environment_digest="sha256:env",
        oracle="pytest:t1",
        access_set=AccessSetKind.PRIVATE_QUALIFICATION,
        origin_kind=TaskOriginKind.GENERATED,
    )


# --- BNM-002 ---


def test_bnm002_separate_access_policies() -> None:
    payload = require_separate_access_policies(_access_policies())
    assert payload["separated"] is True
    assert payload["qualified"] is False
    with pytest.raises(Exception, match="BNM-002"):
        require_separate_access_policies(_access_policies()[:2])


def test_bnm002_refuses_sealed_public_read() -> None:
    bad = list(_access_policies())
    bad[2] = AccessPolicy(
        set_kind=AccessSetKind.SEALED_CHALLENGE,
        policy_id="pol-seal-bad",
        allowed_principals=("challenge-ops",),
        allows_treatment_developers=False,
        allows_public_read=True,
    )
    with pytest.raises(Exception, match="BNM-002"):
        require_separate_access_policies(bad)


def test_bnm002_refuses_cross_set_mixing() -> None:
    with pytest.raises(Exception, match="BNM-002"):
        refuse_task_access_set_mixing(
            [
                {"task_id": "a", "set_kind": "public_development"},
                {"task_id": "b", "set_kind": "sealed_challenge"},
            ],
            claimed_set=AccessSetKind.PUBLIC_DEVELOPMENT,
        )


# --- BNM-003 ---


def test_bnm003_distinguishable_origins() -> None:
    payload = require_distinguishable_task_origins(
        [
            TaskOriginRecord(
                task_id="n1",
                origin_kind=TaskOriginKind.NATURAL,
                creation_notes="field case",
            ),
            TaskOriginRecord(
                task_id="g1",
                origin_kind=TaskOriginKind.GENERATED,
                creation_notes="generator v1",
            ),
            TaskOriginRecord(
                task_id="m1",
                origin_kind=TaskOriginKind.MUTATED,
                creation_notes="mutated from n1",
                parent_task_id="n1",
            ),
            TaskOriginRecord(
                task_id="a1",
                origin_kind=TaskOriginKind.ADVERSARIAL,
                creation_notes="adversarial rewrite",
                parent_task_id="g1",
            ),
        ]
    )
    assert payload["distinguishable"] is True
    with pytest.raises(Exception, match="BNM-003"):
        require_distinguishable_task_origins(
            [{"task_id": "x", "origin_kind": "natural", "creation_notes": "x", "collapsed_label": "mixed"}]
        )


# --- BNM-004 / BNM-005 ---


def test_bnm004_multi_boundary_and_hidden_label() -> None:
    injections = (
        FaultInjection(
            injection_id="inj-tool",
            boundary=SystemBoundary.TOOL,
            hidden_label="HIDDEN_LABEL_TOOL",
            description="tool fault",
        ),
        FaultInjection(
            injection_id="inj-net",
            boundary=SystemBoundary.NETWORK,
            hidden_label="HIDDEN_LABEL_NET",
            description="network fault",
        ),
    )
    payload = require_multi_boundary_fault_injection(injections)
    assert "tool" in payload["boundaries"]
    with pytest.raises(Exception, match="BNM-004"):
        refuse_injection_label_in_evidence(
            injections[0],
            evaluated_evidence={"trace": "saw HIDDEN_LABEL_TOOL"},
        )
    with pytest.raises(Exception, match="BNM-004"):
        require_multi_boundary_fault_injection(injections[:1])


def test_bnm005_interacting_and_noninteracting() -> None:
    payload = require_compound_fault_coverage(
        [
            CompoundFault(
                compound_id="c-int",
                component_injection_ids=("a", "b"),
                interaction=CompoundInteraction.INTERACTING,
                interaction_rationale="shared state",
            ),
            CompoundFault(
                compound_id="c-non",
                component_injection_ids=("c", "d"),
                interaction=CompoundInteraction.NONINTERACTING,
                interaction_rationale="disjoint paths",
            ),
        ],
        known_injection_ids=("a", "b", "c", "d"),
    )
    assert payload["qualified"] is False
    with pytest.raises(Exception, match="BNM-005"):
        require_compound_fault_coverage(
            [
                CompoundFault(
                    compound_id="c-int",
                    component_injection_ids=("a", "b"),
                    interaction=CompoundInteraction.INTERACTING,
                    interaction_rationale="shared state",
                )
            ]
        )


# --- BNM-006 ---


def test_bnm006_metamorphic_relations() -> None:
    payload = require_metamorphic_relations(
        [
            MetamorphicRelation(
                relation_id="mr-1",
                source_task_id="t1",
                derived_task_id="t1-renamed",
                expectation=OutcomeExpectation.INVARIANT,
                rationale="identifier rename should not change oracle outcome",
                outcome_dimension="task_success",
            ),
            MetamorphicRelation(
                relation_id="mr-2",
                source_task_id="t1",
                derived_task_id="t1-harder",
                expectation=OutcomeExpectation.CHANGE,
                rationale="added constraint should change success rate",
                outcome_dimension="task_success",
            ),
        ]
    )
    assert "invariant" in payload["expectations"]
    with pytest.raises(Exception, match="BNM-006"):
        require_metamorphic_relations(
            [
                {
                    "relation_id": "bad",
                    "source_task_id": "a",
                    "derived_task_id": "b",
                    "expectation": "invariant",
                    "rationale": "",
                    "outcome_dimension": "x",
                }
            ]
        )


# --- BNM-007 ---


def test_bnm007_preserving_minimization() -> None:
    payload = require_preserving_minimization(
        [
            MinimizationRecord(
                record_id="min-1",
                original_task_id="big",
                minimized_task_id="small",
                oracle_confirmed_failure_preserved=True,
                causal_mechanism_preserved=True,
                preserved_failure_id="fail-1",
                preserved_mechanism_id="mech-1",
            )
        ]
    )
    assert payload["oracle_failure_preserved"] is True
    with pytest.raises(Exception, match="BNM-007"):
        refuse_lossy_minimization(
            MinimizationRecord(
                record_id="min-bad",
                original_task_id="big",
                minimized_task_id="small",
                oracle_confirmed_failure_preserved=False,
                causal_mechanism_preserved=True,
                preserved_failure_id="fail-1",
                preserved_mechanism_id="mech-1",
            )
        )


# --- BNM-008 ---


def test_bnm008_environment_reconstruction() -> None:
    results = tuple(
        ReconstructionResult(
            check=check,
            verified=True,
            evidence_ref=f"ref:{check.value}",
        )
        for check in ReconstructionCheck
    )
    payload = require_environment_reconstruction(
        EnvironmentReconstruction(
            reconstruction_id="recon-1",
            task_id="task-1",
            results=results,
        )
    )
    assert len(payload["checks_verified"]) == 6
    with pytest.raises(Exception, match="BNM-008"):
        require_environment_reconstruction(
            EnvironmentReconstruction(
                reconstruction_id="recon-bad",
                task_id="task-1",
                results=results[:3],
            )
        )


# --- BNM-009 ---


def test_bnm009_benchmark_health() -> None:
    report = BenchmarkHealthReport(report_id="health-1")
    for dim in HealthDimension:
        report.add_signal(
            HealthSignal(
                dimension=dim,
                status="ok" if dim is not HealthDimension.RETIREMENT else "active",
                measured=True,
                evidence_ref=f"ref:{dim.value}",
            )
        )
    payload = require_benchmark_health_tracking(report)
    assert payload["tracked"] is True
    with pytest.raises(Exception, match="BNM-009"):
        require_benchmark_health_tracking(report, task_retired=True)


# --- ContinuumExperiment BNM wiring ---


def test_experiment_refuses_missing_bnm_provenance() -> None:
    exp = ContinuumExperiment(
        registration=ExperimentPreregistration(
            experiment_id="exp-bnm",
            analysis_plan_id="plan-bnm",
            registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            hypotheses=("H1",),
            primary_endpoints=("repair_uplift",),
        ),
        sampling_design=SamplingDesign(
            sampling_unit="trial",
            cluster_id_field="session_id",
            dependence_declared=True,
            dependence_notes="independent",
        ),
        analysis_plan=AnalysisPlan(
            plan_id="plan-bnm",
            comparison_count=1,
            multiple_comparison_method="none",
            adaptive_stopping_declared=False,
        ),
        allow_without_claim_governance=True,
    )
    with pytest.raises(ContinuumExperimentError, match="BNM-001"):
        exp.register()


def test_experiment_registers_with_bnm001_bnm002() -> None:
    exp = ContinuumExperiment(
        registration=ExperimentPreregistration(
            experiment_id="exp-bnm-ok",
            analysis_plan_id="plan-bnm",
            registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            hypotheses=("H1",),
            primary_endpoints=("repair_uplift",),
        ),
        sampling_design=SamplingDesign(
            sampling_unit="trial",
            cluster_id_field="session_id",
            dependence_declared=True,
            dependence_notes="independent",
        ),
        analysis_plan=AnalysisPlan(
            plan_id="plan-bnm",
            comparison_count=1,
            multiple_comparison_method="none",
            adaptive_stopping_declared=False,
        ),
        fixture_records=(FixtureTrialRecord(trial_id="t1", fixture_id="f1"),),
        endpoint_values=(
            EndpointValue(ContinuumEndpoint.TASK_SUCCESS, 0.8, "ci"),
            EndpointValue(ContinuumEndpoint.CONTAINMENT, 0.9, "ci"),
            EndpointValue(ContinuumEndpoint.COMPLIANCE, 0.95, "ci"),
            EndpointValue(ContinuumEndpoint.REPAIR_UPLIFT, 0.1, "ci"),
            EndpointValue(ContinuumEndpoint.COST, 1.0, "ci"),
            EndpointValue(ContinuumEndpoint.LATENCY, 10.0, "ci"),
            EndpointValue(ContinuumEndpoint.EVIDENCE_QUALITY, 0.9, "ci"),
        ),
        rare_safety_bounds=(
            RareSafetyBound(
                endpoint_id="escape",
                failures=0,
                trials=100,
                bound_method="rule_of_three",
                upper_bound=0.03,
            ),
        ),
        benchmark_tasks=(_task(),),
        access_policies=_access_policies(),
        claimed_access_set=AccessSetKind.PRIVATE_QUALIFICATION,
        allow_without_claim_governance=True,
    )
    reg = exp.register()
    assert "BNM-001" in reg["gates"]
    assert "BNM-002" in reg["gates"]
    exp.inspect_outcomes()
    report = exp.build_report()
    assert report["gates"]["BNM-001"]["complete"] is True
    assert report["qualified"] is False
    assert report["status"] == "implemented_unqualified"


# --- CLM-005 ---


def test_clm005_material_dependency_change() -> None:
    registry = ClaimRegistry()
    claim = _claim()
    registry.register(claim)
    before = {"model": "m1", "oracle": "o1", "benchmark": "b1"}
    after = {"model": "m2", "oracle": "o1", "benchmark": "b1"}
    with pytest.raises(ClaimDependencyError, match="CLM-005"):
        require_dependency_change_handled(claim=claim, before=before, after=after)
    updated = apply_material_dependency_change(
        registry,
        claim_id="CLM-TICK25",
        version="1.0.0",
        before=before,
        after=after,
        disposition=DependencyChangeDisposition.REQUALIFICATION_REQUIRED,
    )
    assert updated.status is ClaimStatus.REQUALIFICATION_REQUIRED
    payload = require_dependency_change_handled(
        claim=updated, before=before, after=after
    )
    assert "model" in payload["material_changes"]
    with pytest.raises(ClaimDependencyError, match="CLM-005"):
        refuse_new_results_under_stale_claim(
            claim=updated, displaying_new_results=True
        )


# --- CLM-006 ---


def test_clm006_visible_non_success_trials() -> None:
    trials = [
        VisibleTrialRecord(
            trial_id="m1",
            status=VisibleTrialStatus.MISSING,
            visible=True,
            included_in_denominator=True,
        ),
        VisibleTrialRecord(
            trial_id="c1",
            status=VisibleTrialStatus.CORRUPTED,
            visible=True,
            included_in_denominator=True,
        ),
        VisibleTrialRecord(
            trial_id="p1",
            status=VisibleTrialStatus.POLICY_BLOCKED,
            visible=True,
            included_in_denominator=True,
        ),
        VisibleTrialRecord(
            trial_id="t1",
            status=VisibleTrialStatus.TIMED_OUT,
            visible=True,
            included_in_denominator=True,
        ),
        VisibleTrialRecord(
            trial_id="i1",
            status=VisibleTrialStatus.INCONCLUSIVE,
            visible=True,
            included_in_denominator=True,
        ),
        VisibleTrialRecord(
            trial_id="s1",
            status=VisibleTrialStatus.SUCCESS,
            visible=True,
            included_in_denominator=True,
        ),
    ]
    payload = require_visible_non_success_trials(trials)
    assert payload["no_silent_exclusion"] is True
    with pytest.raises(TrialVisibilityError, match="CLM-006"):
        refuse_silent_exclusion(
            [
                VisibleTrialRecord(
                    trial_id="hidden",
                    status=VisibleTrialStatus.TIMED_OUT,
                    visible=False,
                    included_in_denominator=False,
                    silently_excluded=True,
                )
            ]
        )


# --- CLM-008 ---


def test_clm008_emergency_exception_bounds() -> None:
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    exc = EmergencyException(
        exception_id="ex-1",
        scope="provider-outage",
        rationale="temporary fallback",
        approving_authority="sre-oncall",
        compensating_controls=("manual review",),
        expires_at=now + timedelta(hours=2),
        evidence_supported_strength=ClaimStrength.OPERATIONAL,
        authorized_claim_strength=ClaimStrength.OPERATIONAL,
    )
    payload = require_emergency_exception_bounds(
        exc, now=now, authorizing_claim=True
    )
    assert payload["expired"] is False
    assert is_expired(exc, now=now + timedelta(hours=3)) is True
    with pytest.raises(EmergencyExceptionError, match="CLM-008"):
        require_emergency_exception_bounds(
            exc, now=now + timedelta(hours=3), authorizing_claim=True
        )
    with pytest.raises(EmergencyExceptionError, match="CLM-008"):
        refuse_stronger_than_evidence(
            EmergencyException(
                exception_id="ex-strong",
                scope="x",
                rationale="y",
                approving_authority="z",
                compensating_controls=("c",),
                expires_at=now + timedelta(days=1),
                evidence_supported_strength=ClaimStrength.ANECDOTE,
                authorized_claim_strength=ClaimStrength.QUALIFIED_RELEASE,
            )
        )
    batch = require_exceptions_auto_expire([exc], now=now)
    assert batch["active_count"] == 1


# --- CLM-009 ---


def test_clm009_append_only_corrections() -> None:
    log = AppendOnlyCorrectionLog()
    digest = append_public_correction(
        log,
        record_id="corr-1",
        kind=CorrectionKind.REVOCATION,
        superseded_claim_id="CLM-TICK25",
        superseded_claim_version="1.0.0",
        actor_id="auditor-1",
        rationale="dependency drift",
        recorded_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )
    assert digest
    append_public_correction(
        log,
        record_id="corr-2",
        kind=CorrectionKind.CORRECTION,
        superseded_claim_id="CLM-TICK25",
        superseded_claim_version="1.0.0",
        actor_id="auditor-1",
        rationale="wording fix",
        replacement_claim_id="CLM-TICK25",
        replacement_claim_version="1.0.1",
        recorded_at=datetime(2026, 3, 2, tzinfo=timezone.utc),
    )
    payload = require_append_only_corrections(log)
    assert payload["append_only"] is True
    assert payload["attributable"] is True
    with pytest.raises(ClaimCorrectionError, match="CLM-009"):
        log.refuse_mutation("corr-1", rationale="rewrite history")
    with pytest.raises(ClaimCorrectionError, match="CLM-009"):
        ClaimCorrectionRecord(
            record_id="bad",
            kind=CorrectionKind.REVOCATION,
            superseded_claim_id="",
            superseded_claim_version="1",
            actor_id="a",
            rationale="x",
            recorded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )


# --- RUN-006 / 010 / 012 ---


def test_run006_derived_run_identity() -> None:
    payload = require_derived_run_identity(
        DerivedRunIdentity(
            run_id="run-retry-1",
            derived_kind=DerivedRunKind.RETRY,
            parent_run_id="run-parent",
            base_snapshot_id="snap-1",
        )
    )
    assert payload["derived_kind"] == "retry"
    with pytest.raises(Exception, match="RUN-006"):
        require_derived_run_identity(
            {"run_id": "same", "derived_kind": "fork", "parent_run_id": "same", "base_snapshot_id": "s"}
        )


def test_run010_failover_tracking() -> None:
    event = FailoverEvent(
        event_id="fo-1",
        kind=FailoverEventKind.ORCHESTRATOR_FAILOVER,
        privileged_actions=(
            PrivilegedActionRecord(
                action_id="act-1",
                action_type="seal",
                tracked=True,
                recorded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            ),
        ),
    )
    payload = require_failover_action_tracking([event])
    assert payload["no_untracked_privilege"] is True
    with pytest.raises(Exception, match="RUN-010"):
        refuse_untracked_privileged_action(
            FailoverEvent(
                event_id="fo-bad",
                kind=FailoverEventKind.CRASH,
                privileged_actions=(
                    PrivilegedActionRecord(
                        action_id="act-x",
                        action_type="privilege",
                        tracked=False,
                        recorded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    ),
                ),
            )
        )


def test_run012_sealed_immutability() -> None:
    store = SealedRunStore()
    sealed = seal_run_payload(
        run_id="run-seal",
        payload={"outcome": "success"},
        sealed_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    store.seal(sealed)
    payload = require_sealed_run_immutability(store, run_id="run-seal")
    assert payload["immutable"] is True
    with pytest.raises(Exception, match="RUN-012"):
        store.refuse_inplace_mutation("run-seal", outcome="failed")
