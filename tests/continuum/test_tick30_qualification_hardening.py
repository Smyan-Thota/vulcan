"""Wave-0 tick 30: wire refuse_qualified_flag into emit paths + Claim guard."""

from __future__ import annotations

from datetime import datetime, timezone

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
from vulcan_continuum.qualification import QualificationReadinessError
from vulcan_continuum.qualification.readiness import (
    finalize_unqualified_emit,
    refuse_qualified_in_tree,
)
from vulcan_continuum.reporting import build_trial_report_card


def _claim(**overrides: object) -> Claim:
    base = {
        "claim_id": "CLM-TICK30",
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
    base: dict[str, object] = {
        "registration": ExperimentPreregistration(
            experiment_id="exp-tick30",
            analysis_plan_id="plan-30",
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
            plan_id="plan-30",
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


def test_refuse_qualified_in_tree_catches_nested_true() -> None:
    payload = {
        "qualified": False,
        "gates": {"inner": {"qualified": True}},
    }
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_in_tree(payload)


def test_finalize_unqualified_emit_forces_false_and_refuses_nested_slips() -> None:
    # Top-level qualified=True must raise loudly (tick 31); nested still raises.
    with pytest.raises(QualificationReadinessError, match="blockers"):
        finalize_unqualified_emit({"qualified": True, "nested": {"qualified": False}})
    with pytest.raises(QualificationReadinessError, match="blockers"):
        finalize_unqualified_emit({"nested": {"qualified": True}})
    sealed = finalize_unqualified_emit({"qualified": False, "nested": {"qualified": False}})
    assert sealed["qualified"] is False
    # Absent/non-qualified status is left alone; only "qualified" is rewritten.
    assert sealed.get("status", "implemented_unqualified") != "qualified"


def test_claim_direct_construction_refuses_qualified_status() -> None:
    with pytest.raises(ValidationError, match="QUALIFIED"):
        _claim(status=ClaimStatus.QUALIFIED)


def test_claim_registry_still_refuses_qualified_update() -> None:
    registry = ClaimRegistry()
    registry.register(_claim())
    with pytest.raises(QualificationReadinessError, match="QUALIFIED"):
        registry.update_status("CLM-TICK30", "1.0.0", ClaimStatus.QUALIFIED)


def test_experiment_register_requires_claim_governance_unless_opt_in() -> None:
    exp = _experiment()
    with pytest.raises(ContinuumExperimentError, match="claim_governance"):
        exp.register()


def test_experiment_build_report_finalize_unqualified() -> None:
    exp = _experiment(allow_without_claim_governance=True)
    exp.register()
    exp.inspect_outcomes()
    report = exp.build_report()
    assert report["qualified"] is False
    assert report["status"] == "implemented_unqualified"


def test_formal_gate_finalize_unqualified() -> None:
    result = require_independent_lifecycle_model(build_default_lifecycle_model())
    assert result["qualified"] is False


def test_claim_governance_report_finalize_unqualified() -> None:
    state = ClaimGovernanceState(registry=ClaimRegistry())
    state.registry.register(_claim())
    report = build_claim_governance_report(state, claim_id="CLM-TICK30", version="1.0.0")
    assert report["qualified"] is False


def test_report_card_finalize_unqualified() -> None:
    card = build_trial_report_card(
        trial_id="trial-tick30",
        run_id="run-tick30",
        trial_result_cards=[{"ADAPTER_MODE": "simulated", "status": "success"}],
    )
    assert card.get("qualified", False) is False


def test_experiment_register_opt_in_without_governance() -> None:
    exp = _experiment(allow_without_claim_governance=True)
    reg = exp.register()
    assert reg["registered"] is True
    assert reg["qualified"] is False
