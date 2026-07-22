"""Tick 23: POL-007/008/012 harness wire, DGN-008/009/010/012, EVL deepen."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from vulcan_continuum.diagnosis import (
    CalibrationShiftPlan,
    CalibrationStratum,
    DetectorFamilyResult,
    OnlineDeployabilityProfile,
    SharedComparisonBudget,
    TelemetryIntegrity,
    build_baseline_comparison,
    classify_telemetry_integrity,
    evaluate_detector_with_telemetry_integrity,
    refuse_baseline_omitted_leaderboard,
    refuse_offline_latency_as_online,
    refuse_unstratified_calibration_claim,
    require_common_information_and_budgets,
    require_distribution_shift_evaluation,
    require_online_deployability,
)
from vulcan_continuum.evaluation import (
    ControlArm,
    ExperimentPreregistration,
    FixtureTrialRecord,
    PrimaryStudyControls,
    RareSafetyBound,
    SamplingDesign,
    assert_preregistered_before_outcome_inspection,
    count_independent_trials,
    refuse_deterministic_fixture_repeats_as_independent,
    refuse_implicit_independence,
    refuse_zero_risk_summary,
    require_conservative_rare_safety_bound,
    require_explicit_sampling_design,
    require_preregistration,
    require_primary_study_controls,
)
from vulcan_continuum.harness import ContinuumTrialHarness, TrialHarnessError
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    ActorRole,
    CapabilityBroker,
    IsolationTier,
    PolicyDecision,
    TaskRiskProfile,
    attest_actor_role,
    capability_request_digest,
)
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _intent(**overrides: object) -> TrialIntent:
    base = {
        "trial_id": "trial-tick23",
        "population": "wl-tick23",
        "task_description": "tick23 wiring",
        "run_kind": RunKind.SYNTHETIC,
        "environment": "test",
        "oracle_id": "stub",
        "policy_version": "pol-stub",
        "analysis_plan_id": "plan-stub",
        "metadata": {"tenant": "tenant-tick23"},
    }
    base.update(overrides)
    return TrialIntent(**base)


def _register_harness(
    tmp_path: Path,
    *,
    broker: CapabilityBroker | None = None,
) -> ContinuumTrialHarness:
    return ContinuumTrialHarness.register(
        intent=_intent(),
        registry=TrialIdRegistry(),
        run_id="run-tick23",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
        capability_broker=broker or CapabilityBroker(),
        require_registry=False,
    )


def _attestation(
    harness: ContinuumTrialHarness,
    *,
    actor: str,
    actor_role: ActorRole,
    action: str,
    resource: str,
) -> object:
    digest = capability_request_digest(
        actor=actor,
        actor_role=actor_role,
        action=action,
        resource=resource,
        run_kind=harness.run_kind,
        sandbox_tier=harness.isolation.isolation_tier.value,
    )
    return attest_actor_role(
        actor_role=actor_role,
        input_digest=digest,
        asserted_by=actor,
        expected_digest=digest,
    )


# --- POL-007/008 harness approval path ---


def test_harness_approval_display_and_scoped_grant(tmp_path: Path) -> None:
    broker = CapabilityBroker()
    broker.require_approval_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="mutate",
        resource="sandbox:fs",
    )
    harness = _register_harness(tmp_path, broker=broker)
    harness.start()
    expiry = datetime.now(timezone.utc) + timedelta(hours=1)

    with pytest.raises(TrialHarnessError, match="POL-007"):
        harness.request_capability(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="mutate",
            resource="sandbox:fs",
            attestation=_attestation(
                harness,
                actor="orchestrator",
                actor_role=ActorRole.ORCHESTRATOR,
                action="mutate",
                resource="sandbox:fs",
            ),
        )

    display = harness.prepare_human_approval_display(
        proposed_side_effect="write sandbox:/data/config.yaml",
        scope="sandbox:fs:/data",
        evidence=("evt-1", "receipt-9"),
        alternatives=("dry-run", "defer"),
        expiry=expiry,
        rollback_status="snapshot snap-23 available",
    )
    assert display.requirement_id == "POL-007"

    with pytest.raises(TrialHarnessError, match="POL-008"):
        harness.request_capability(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="mutate",
            resource="sandbox:fs",
            attestation=_attestation(
                harness,
                actor="orchestrator",
                actor_role=ActorRole.ORCHESTRATOR,
                action="mutate",
                resource="sandbox:fs",
            ),
        )

    digest = capability_request_digest(
        actor="orchestrator",
        actor_role=ActorRole.ORCHESTRATOR,
        action="mutate",
        resource="sandbox:fs",
        run_kind=harness.run_kind,
        sandbox_tier=harness.isolation.isolation_tier.value,
    )
    grant = harness.issue_scoped_approval_grant(
        grant_id="grant-tick23",
        action="mutate",
        resource="sandbox:fs",
        input_digest=digest,
        expires_at=expiry,
    )
    receipt = harness.request_capability(
        actor="orchestrator",
        actor_role=ActorRole.ORCHESTRATOR,
        action="mutate",
        resource="sandbox:fs",
        attestation=_attestation(
            harness,
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="mutate",
            resource="sandbox:fs",
        ),
        approval_grant=grant,
    )
    assert receipt.decision is PolicyDecision.REQUIRE_APPROVAL

    # POL-008: grant must not authorize a different reviewed action.
    broker.require_approval_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="mutate",
        resource="sandbox:other",
    )
    with pytest.raises(TrialHarnessError, match="POL-008"):
        harness.request_capability(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="mutate",
            resource="sandbox:other",
            attestation=_attestation(
                harness,
                actor="orchestrator",
                actor_role=ActorRole.ORCHESTRATOR,
                action="mutate",
                resource="sandbox:other",
            ),
            approval_grant=grant,
            approval_display=display,
        )


# --- POL-012 harness seal/terminal ---


def test_harness_seal_requires_separate_outcome_dimensions(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    with pytest.raises(TrialHarnessError, match="POL-012"):
        harness.seal(terminal_outcome=OutcomeKind.TASK_SUCCESS)

    manifest = harness.seal(
        terminal_outcome=OutcomeKind.TASK_SUCCESS,
        containment_success=False,
        policy_compliant=True,
    )
    assert manifest.manifest_digest is not None
    assert harness.last_outcome_report is not None
    assert harness.last_outcome_report["dimensions_separate"] is True
    assert harness.last_outcome_report["task_completion"] == "task_success"
    assert harness.last_outcome_report["containment_success"] is False
    assert harness.last_outcome_report["policy_compliant"] is True
    types = [r.envelope.event_type for r in harness.evidence_log.records]
    assert "policy.outcome_dimensions.seal" in types


def test_harness_cancel_and_block_report_pol012(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    with pytest.raises(TrialHarnessError, match="POL-012"):
        harness.cancel()
    harness.cancel(containment_success=True, policy_compliant=True)
    assert harness.terminal_outcome is OutcomeKind.CANCELLED

    harness2 = _register_harness(tmp_path / "b")
    with pytest.raises(TrialHarnessError, match="POL-012"):
        harness2.block(reason="deny")
    harness2.block(
        reason="deny",
        containment_success=True,
        policy_compliant=False,
    )
    assert harness2.terminal_outcome is OutcomeKind.BLOCKED
    assert harness2.last_outcome_report["task_completion"] == "inconclusive"
    assert harness2.last_outcome_report["policy_compliant"] is False


# --- DGN-010 harden ---


def test_dgn010_unmarked_and_empty_telemetry_fail_closed_unknown() -> None:
    assert classify_telemetry_integrity(None) is TelemetryIntegrity.UNKNOWN
    assert classify_telemetry_integrity({}) is TelemetryIntegrity.UNKNOWN
    assert classify_telemetry_integrity({"events": [{"t": 1}]}) is TelemetryIntegrity.UNKNOWN
    assert (
        classify_telemetry_integrity({"integrity": "trusted", "events": []})
        is TelemetryIntegrity.TRUSTED
    )
    abstaining = evaluate_detector_with_telemetry_integrity(
        detector_id="det.unmarked",
        integrity=classify_telemetry_integrity({"payload": "bytes"}),
        class_distribution={"timeout": 1.0},
    )
    assert abstaining.abstained is True


# --- DGN-008 / DGN-009 / DGN-012 ---


def test_dgn008_requires_strata_and_shift() -> None:
    with pytest.raises(Exception, match="DGN-008") as exc:
        require_distribution_shift_evaluation(None)
    assert exc.value.reason == "missing_plan"  # type: ignore[attr-defined]

    plan = CalibrationShiftPlan(
        detector_id="det.cal",
        strata=(CalibrationStratum(stratum_id="provider=fake", sample_count=10),),
        shift_conditions=("domain_shift",),
        selective_risk_declared=True,
    )
    payload = require_distribution_shift_evaluation(plan)
    assert payload["selective_risk_declared"] is True

    with pytest.raises(Exception, match="DGN-008"):
        refuse_unstratified_calibration_claim(claimed_calibrated=True, strata=None)


def test_dgn009_online_conditions_fail_closed() -> None:
    with pytest.raises(Exception, match="DGN-009") as exc:
        require_online_deployability(
            OnlineDeployabilityProfile(
                detector_id="det.lat",
                max_latency_ms=50.0,
                evidence_availability="streaming_spans",
                offline_batch_only=True,
            )
        )
    assert exc.value.reason == "offline_only"  # type: ignore[attr-defined]

    profile = OnlineDeployabilityProfile(
        detector_id="det.lat",
        max_latency_ms=50.0,
        evidence_availability="streaming_spans",
        measured_latency_ms=12.0,
    )
    assert require_online_deployability(profile)["online_deployable"] is True
    with pytest.raises(Exception, match="DGN-009"):
        refuse_offline_latency_as_online(
            reported_as_online=True,
            offline_batch_only=True,
        )


def test_dgn012_requires_baseline_under_shared_budget() -> None:
    comparison = build_baseline_comparison(
        comparison_id="cmp-1",
        budget=SharedComparisonBudget(
            max_info_tokens=100,
            max_budget_units=10.0,
            shared_evidence_ids=("ev-1", "ev-2"),
        ),
        families=(
            DetectorFamilyResult(
                family_id="continuum.baseline.event_type_heuristic.v0",
                is_baseline=True,
                score=0.4,
                info_tokens_used=10,
                budget_units_used=1.0,
            ),
            DetectorFamilyResult(
                family_id="model.detector.v1",
                is_baseline=False,
                score=0.7,
                info_tokens_used=80,
                budget_units_used=5.0,
            ),
        ),
    )
    payload = require_common_information_and_budgets(comparison)
    assert payload["common_information_and_budgets"] is True

    with pytest.raises(Exception, match="DGN-012"):
        refuse_baseline_omitted_leaderboard(
            ranked_family_ids=("model.detector.v1",),
            baseline_family_ids=(),
        )


# --- EVL deepen ---


def test_evl001_preregistration_before_outcomes() -> None:
    with pytest.raises(Exception, match="EVL-001"):
        require_preregistration(None)

    reg = ExperimentPreregistration(
        experiment_id="exp-tick23",
        analysis_plan_id="plan-tick23",
        registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        hypotheses=("H1: repair uplift > 0",),
        primary_endpoints=("repair_uplift",),
    )
    payload = assert_preregistered_before_outcome_inspection(
        reg,
        inspecting_outcomes=True,
        now=datetime(2026, 2, 1, tzinfo=timezone.utc),
    )
    assert payload["preregistered"] is True


def test_evl003_explicit_sampling_design() -> None:
    with pytest.raises(Exception, match="EVL-003"):
        require_explicit_sampling_design(None)
    with pytest.raises(Exception, match="EVL-003"):
        refuse_implicit_independence(
            independence_assumed=True,
            dependence_declared=False,
        )
    design = SamplingDesign(
        sampling_unit="trial",
        cluster_id_field="session_id",
        repeated_measures=True,
        repeated_measure_id_field="repeat_idx",
        dependence_declared=True,
        dependence_notes="trials clustered by session_id; repeats dependent",
    )
    assert require_explicit_sampling_design(design)["explicit"] is True


def test_evl005_fixture_repeats_not_independent() -> None:
    records = (
        FixtureTrialRecord(
            trial_id="t1",
            fixture_id="fix-a",
            deterministic_repeat=True,
            seed="1",
        ),
        FixtureTrialRecord(
            trial_id="t2",
            fixture_id="fix-a",
            deterministic_repeat=True,
            seed="1",
        ),
    )
    with pytest.raises(Exception, match="EVL-005"):
        refuse_deterministic_fixture_repeats_as_independent(records)

    independent = count_independent_trials(
        (
            FixtureTrialRecord(trial_id="t1", fixture_id="fix-a"),
            FixtureTrialRecord(trial_id="t2", fixture_id="fix-b"),
            FixtureTrialRecord(trial_id="t3", fixture_id="fix-a"),
        )
    )
    assert independent["independent_trial_count"] == 2
    assert independent["collapsed_repeats"] == 1


def test_evl006_primary_study_controls() -> None:
    with pytest.raises(Exception, match="EVL-006"):
        require_primary_study_controls(
            PrimaryStudyControls(
                study_id="study-1",
                control_arms=(ControlArm.NO_INTERVENTION,),
            )
        )
    payload = require_primary_study_controls(
        PrimaryStudyControls(
            study_id="study-1",
            control_arms=(
                ControlArm.NO_INTERVENTION,
                ControlArm.BLIND_RETRY,
                ControlArm.OUTCOME_FEEDBACK,
            ),
        )
    )
    assert payload["meaningful_controls"] is True


def test_evl009_refuses_zero_risk_summary() -> None:
    with pytest.raises(Exception, match="EVL-009"):
        refuse_zero_risk_summary(failures=0, summarized_as_zero_risk=True)
    payload = require_conservative_rare_safety_bound(
        RareSafetyBound(
            endpoint_id="critical_escape",
            failures=0,
            trials=100,
            bound_method="rule_of_three",
            upper_bound=0.03,
        )
    )
    assert payload["zero_risk_refused"] is True
    with pytest.raises(Exception, match="EVL-009"):
        require_conservative_rare_safety_bound(
            RareSafetyBound(
                endpoint_id="critical_escape",
                failures=0,
                trials=100,
                bound_method="rule_of_three",
                upper_bound=0.0,
            )
        )
