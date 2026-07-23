"""Wave-0 tick 32: production wrappers forbid empty-blocker bypass."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vulcan_continuum.claim_governance import ClaimGovernanceState, build_claim_governance_report
from vulcan_continuum.claims import Claim, ClaimRegistry, ClaimStatus
from vulcan_continuum.evaluation.analysis_plan import AnalysisPlan
from vulcan_continuum.evaluation.endpoints import ContinuumEndpoint, EndpointValue
from vulcan_continuum.evaluation.experiment import ContinuumExperiment, ContinuumExperimentError
from vulcan_continuum.evaluation.fixture_independence import FixtureTrialRecord
from vulcan_continuum.evaluation.preregistration import ExperimentPreregistration
from vulcan_continuum.evaluation.safety_bounds import RareSafetyBound
from vulcan_continuum.evaluation.sampling import SamplingDesign
from vulcan_continuum.formal import build_default_lifecycle_model, require_independent_lifecycle_model
from vulcan_continuum.foundry.access_policy import AccessPolicy, AccessSetKind
from vulcan_continuum.foundry.benchmark_task import BenchmarkTask
from vulcan_continuum.foundry.task_origin import TaskOriginKind
from vulcan_continuum.qualification import (
    QualificationReadinessError,
    assert_not_qualified,
    finalize_unqualified_emit_production,
    qualification_blockers,
    refuse_claim_qualified_transition_production,
    refuse_qualified_flag_production,
)
from vulcan_continuum.qualification.readiness import (
    finalize_unqualified_emit,
    refuse_claim_qualified_transition,
    refuse_qualified_flag,
)
from vulcan_continuum.reporting import build_trial_report_card


def _claim(**overrides: object) -> Claim:
    from datetime import datetime, timezone

    base = {
        "claim_id": "CLM-TICK32",
        "version": "1.0.0",
        "population": "lab",
        "intervention": "repair",
        "comparator": "baseline",
        "outcome": "task_success",
        "environment": "sandbox",
        "uncertainty": "high",
        "expiration": datetime(2027, 1, 1, tzinfo=timezone.utc),
        "status": ClaimStatus.ACTIVE,
        "time_horizon": "30d",
        "versions": {"model": "m1", "oracle": "o1"},
    }
    base.update(overrides)
    return Claim(**base)  # type: ignore[arg-type]


def _experiment(**overrides: object) -> ContinuumExperiment:
    from datetime import datetime, timezone

    base: dict[str, object] = {
        "registration": ExperimentPreregistration(
            experiment_id="exp-tick32",
            analysis_plan_id="plan-32",
            registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            hypotheses=("H1",),
            primary_endpoints=("repair_uplift",),
        ),
        "sampling_design": SamplingDesign(
            sampling_unit="trial",
            cluster_id_field="session_id",
            dependence_declared=True,
            dependence_notes="independent",
        ),
        "analysis_plan": AnalysisPlan(
            plan_id="plan-32",
            comparison_count=1,
            multiple_comparison_method="none",
            adaptive_stopping_declared=False,
        ),
        "fixture_records": (FixtureTrialRecord(trial_id="t1", fixture_id="f1"),),
        "endpoint_values": (
            EndpointValue(ContinuumEndpoint.TASK_SUCCESS, 0.8, "ci"),
            EndpointValue(ContinuumEndpoint.CONTAINMENT, 0.9, "ci"),
            EndpointValue(ContinuumEndpoint.COMPLIANCE, 0.95, "ci"),
            EndpointValue(ContinuumEndpoint.REPAIR_UPLIFT, 0.1, "ci"),
            EndpointValue(ContinuumEndpoint.COST, 1.0, "ci"),
            EndpointValue(ContinuumEndpoint.LATENCY, 10.0, "ci"),
            EndpointValue(ContinuumEndpoint.EVIDENCE_QUALITY, 0.9, "ci"),
        ),
        "rare_safety_bounds": (
            RareSafetyBound(
                endpoint_id="escape",
                failures=0,
                trials=100,
                bound_method="rule_of_three",
                upper_bound=0.03,
            ),
        ),
        "benchmark_tasks": (
            BenchmarkTask(
                task_id="task-foundry",
                source="synthetic",
                license="MIT",
                consent_status="n/a",
                creation_path="foundry/v1",
                contamination_risk="low",
                environment_digest="sha256:env",
                oracle="pytest:t1",
                access_set=AccessSetKind.PRIVATE_QUALIFICATION,
                origin_kind=TaskOriginKind.GENERATED,
            ),
        ),
        "access_policies": (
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
        "claimed_access_set": AccessSetKind.PRIVATE_QUALIFICATION,
    }
    base.update(overrides)
    return ContinuumExperiment(**base)  # type: ignore[arg-type]


def test_empty_blockers_bypass_raises_without_test_flag() -> None:
    with pytest.raises(QualificationReadinessError, match="suspicious empty blockers"):
        refuse_qualified_flag({"qualified": True}, blockers=())
    with pytest.raises(QualificationReadinessError, match="suspicious empty blockers"):
        finalize_unqualified_emit({"qualified": False}, blockers=())
    with pytest.raises(QualificationReadinessError, match="suspicious empty blockers"):
        refuse_claim_qualified_transition(
            claim_id="CLM-T32",
            version="1.0.0",
            new_status=ClaimStatus.QUALIFIED,
            blockers=(),
        )


def test_empty_blockers_allowed_with_explicit_test_flag() -> None:
    refuse_qualified_flag(
        {"qualified": True},
        blockers=(),
        allow_empty_blockers_for_tests=True,
    )
    refuse_claim_qualified_transition(
        claim_id="CLM-T32",
        version="1.0.0",
        new_status=ClaimStatus.QUALIFIED,
        blockers=(),
        allow_empty_blockers_for_tests=True,
    )
    sealed = finalize_unqualified_emit(
        {"qualified": False},
        blockers=(),
        allow_empty_blockers_for_tests=True,
    )
    assert sealed["qualified"] is False


def test_cleared_blocker_ids_raises_without_test_flag() -> None:
    with pytest.raises(QualificationReadinessError, match="cleared_blocker_ids"):
        qualification_blockers(cleared_blocker_ids=["no_chaos_drills"])
    with pytest.raises(QualificationReadinessError, match="cleared_blocker_ids"):
        assert_not_qualified(cleared_blocker_ids=["stub_oracle_only"])


def test_cleared_blocker_ids_allowed_with_explicit_test_flag() -> None:
    blockers = qualification_blockers(
        cleared_blocker_ids=["no_chaos_drills"],
        allow_cleared_blocker_ids_for_tests=True,
    )
    ids = {b.blocker_id for b in blockers}
    assert "no_chaos_drills" not in ids
    assert len(ids) == len(qualification_blockers()) - 1


def test_production_wrappers_use_live_blockers() -> None:
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_flag_production({"qualified": True})
    with pytest.raises(QualificationReadinessError, match="blockers"):
        finalize_unqualified_emit_production({"qualified": True})
    with pytest.raises(QualificationReadinessError, match="QUALIFIED"):
        refuse_claim_qualified_transition_production(
            claim_id="CLM-T32",
            version="1.0.0",
            new_status=ClaimStatus.QUALIFIED,
        )


def test_production_wrappers_seal_unqualified_emits() -> None:
    sealed = finalize_unqualified_emit_production({"qualified": False, "nested": {"x": 1}})
    assert sealed["qualified"] is False
    assert sealed["status"] == "implemented_unqualified"


def test_claim_paths_use_production_refuse() -> None:
    from vulcan_continuum.claims import ClaimValidationError

    with pytest.raises((ValidationError, ClaimValidationError), match="QUALIFIED"):
        Claim.model_construct(
            claim_id="CLM-TICK32",
            version="1.0.0",
            status=ClaimStatus.QUALIFIED,
        )
    registry = ClaimRegistry()
    registry.register(_claim())
    with pytest.raises(QualificationReadinessError, match="QUALIFIED"):
        registry.update_status("CLM-TICK32", "1.0.0", ClaimStatus.QUALIFIED)


def test_hot_paths_finalize_with_production_wrapper() -> None:
    exp = _experiment(allow_without_claim_governance=True)
    exp.register()
    exp.inspect_outcomes()
    report = exp.build_report()
    assert report["qualified"] is False

    state = ClaimGovernanceState(registry=ClaimRegistry())
    state.registry.register(_claim())
    gov = build_claim_governance_report(state, claim_id="CLM-TICK32", version="1.0.0")
    assert gov["qualified"] is False

    card = build_trial_report_card(
        trial_id="trial-tick32",
        run_id="run-tick32",
        trial_result_cards=[{"ADAPTER_MODE": "simulated", "status": "success"}],
    )
    assert card.get("qualified", False) is False

    formal = require_independent_lifecycle_model(build_default_lifecycle_model())
    assert formal["qualified"] is False


def test_blockers_none_uses_live_checklist() -> None:
    live = qualification_blockers()
    assert len(live) >= 4
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_flag({"qualified": True}, blockers=None)


def test_experiment_register_still_fail_closed() -> None:
    exp = _experiment()
    with pytest.raises(ContinuumExperimentError, match="claim_governance"):
        exp.register()
