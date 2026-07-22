"""Tick 27: DAT-001..010, OPS-001..012, HUM-001..009, PRV seal + BNM-010 wiring."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from vulcan_continuum.data_governance import (
    AccessGrant,
    CollectionPolicy,
    CollectionPurpose,
    CollectionRequest,
    DataClass,
    DataDomain,
    DataGovernanceError,
    DataHandlingContext,
    DomainIdentity,
    DomainIsolationRegistry,
    EvidenceTombstone,
    RegulatoryPolicyAttributes,
    RepairMemoryGraph,
    RepairMemoryNode,
    RetentionPolicy,
    SensitiveCaptureAuthorization,
    assert_access_grant_valid,
    delete_source_and_propagate,
    enforce_regulatory_policy_attributes,
    redact_at_collection,
    refuse_cross_domain_access,
    refuse_orphan_derived_after_source_deletion,
    refuse_secrets_in_report_material,
    refuse_sensitive_capture_without_authorization,
    require_deletion_tombstone,
    require_domain_isolation,
    require_purpose_limited_collection,
    require_retention_coverage,
    require_secrets_scrubbed,
    require_sensitive_capture_authorization,
)
from vulcan_continuum.evaluation import ContinuumExperiment
from vulcan_continuum.evaluation.analysis_plan import AnalysisPlan
from vulcan_continuum.evaluation.endpoints import ContinuumEndpoint, EndpointValue
from vulcan_continuum.evaluation.fixture_independence import FixtureTrialRecord
from vulcan_continuum.evaluation.preregistration import ExperimentPreregistration
from vulcan_continuum.evaluation.safety_bounds import RareSafetyBound
from vulcan_continuum.evaluation.sampling import SamplingDesign
from vulcan_continuum.foundry import (
    AccessPolicy,
    AccessSetKind,
    BenchmarkTask,
    ProductionDerivationReview,
    ProductionReviewError,
    TaskOriginKind,
)
from vulcan_continuum.human_factors import (
    AccessibilityValidation,
    AdjudicatorMetrics,
    DualChannelReport,
    HighImpactApprovalPreview,
    HumanDecisionRecord,
    HumanFactorsError,
    OperatorControlAction,
    OperatorSignal,
    OperatorSignalKind,
    ReportWithLimitations,
    StableIdentifierRegistry,
    record_human_decision,
    require_accessibility_validation,
    require_adjudicator_metrics,
    require_dual_channel_report,
    require_high_impact_approval_preview,
    require_limitations_near_positives,
    require_non_approve_only_controls,
    require_operator_signal_distinction,
    require_unique_stable_identifiers,
)
from vulcan_continuum.operations import (
    BackpressureController,
    CapacityCostModel,
    ControlPlaneSLO,
    DegradedModeDeclaration,
    DisasterRecoveryDrill,
    FailSafeResponse,
    FailSafeTrigger,
    IncidentResponseAction,
    OperationalDashboardView,
    OperationsError,
    QualificationRollbackPlan,
    QuotaScope,
    ResourceQuota,
    ShadowCanaryControls,
    refuse_analytics_dependency_for_critical_path,
    refuse_undeclared_claim_under_degraded_mode,
    require_backpressure_quotas,
    require_capacity_cost_model,
    require_degraded_mode_declaration,
    require_disaster_recovery_drill,
    require_drift_monitoring_coverage,
    require_fail_safe_coverage,
    require_incident_response,
    require_live_vs_historical_dashboard_separation,
    require_published_control_plane_slos,
    require_qualified_release_rollback,
    require_shadow_canary_controls,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    KillSwitch,
    SealedRunStore,
    apply_seal_provenance_gates,
    seal_run_payload,
)

# --- DAT ---


def test_dat001_purpose_limited_collection() -> None:
    policy = CollectionPolicy(
        run_kind=RunKind.SYNTHETIC,
        claim_id="CLM-DAT",
        purpose=CollectionPurpose.EVIDENCE,
        allowed_fields=("event_type", "digest"),
    )
    ok = require_purpose_limited_collection(
        CollectionRequest(
            run_kind=RunKind.SYNTHETIC,
            claim_id="CLM-DAT",
            purpose=CollectionPurpose.EVIDENCE,
            fields={"event_type": "x", "digest": "a" * 64},
        ),
        policy,
    )
    assert ok["minimized"] is True
    with pytest.raises(DataGovernanceError, match="DAT-001"):
        require_purpose_limited_collection(
            CollectionRequest(
                run_kind=RunKind.SYNTHETIC,
                claim_id="CLM-DAT",
                purpose=CollectionPurpose.EVIDENCE,
                fields={"event_type": "x", "raw_prompt": "secret"},
            ),
            policy,
        )
    sensitive_policy = CollectionPolicy(
        run_kind=RunKind.SYNTHETIC,
        claim_id="CLM-DAT",
        purpose=CollectionPurpose.EVIDENCE,
        allowed_fields=("raw_prompt",),
    )
    with pytest.raises(DataGovernanceError, match="DAT-002"):
        require_purpose_limited_collection(
            CollectionRequest(
                run_kind=RunKind.SYNTHETIC,
                claim_id="CLM-DAT",
                purpose=CollectionPurpose.EVIDENCE,
                fields={"raw_prompt": "secret"},
            ),
            sensitive_policy,
        )


def test_dat002_sensitive_capture_default_off() -> None:
    payload = require_sensitive_capture_authorization(
        fields={"event_type": "ok"},
        authorization=None,
    )
    assert payload["sensitive_capture"] is False
    with pytest.raises(DataGovernanceError, match="DAT-002"):
        refuse_sensitive_capture_without_authorization(
            fields={"raw_prompt": "leak"},
            authorization=None,
        )
    auth = SensitiveCaptureAuthorization(
        evidence_need="oracle_debug",
        policy_id="pol-sens",
        authorized_by="privacy-officer",
        sensitive_fields=("raw_prompt",),
    )
    allowed = require_sensitive_capture_authorization(
        fields={"raw_prompt": "x"},
        authorization=auth,
    )
    assert allowed["sensitive_capture"] is True


def test_dat003_007_redaction_and_secrets() -> None:
    result, record = redact_at_collection(
        {"token": "sekrit", "note": "ok"},
        actor_id="collector-1",
        secret_values=("sekrit",),
    )
    assert "[REDACTED]" in str(result.payload)
    assert record.stage == "near_collection"
    scrubbed = require_secrets_scrubbed(
        {"api_key": "abcd", "body": "hold abcd"},
        known_secrets=("abcd",),
    )
    assert scrubbed["qualified"] is False
    with pytest.raises(DataGovernanceError, match="DAT-007"):
        refuse_secrets_in_report_material({"x": "abcd"}, secrets=("abcd",))


def test_dat004_005_isolation_and_access() -> None:
    registry = DomainIsolationRegistry()
    registry.bind(
        "res-1",
        DomainIdentity(domain=DataDomain.TENANT, identity_id="tenant-a"),
    )
    require_domain_isolation(
        registry,
        resource_id="res-1",
        actor=DomainIdentity(domain=DataDomain.TENANT, identity_id="tenant-a"),
    )
    with pytest.raises(DataGovernanceError, match="DAT-004"):
        refuse_cross_domain_access(
            resource_domain=DataDomain.TENANT,
            actor_domain=DataDomain.INCIDENT,
            same_identity=False,
        )
    grant = AccessGrant(
        grant_id="g1",
        actor_id="alice",
        domain=DataDomain.BENCHMARK,
        resource_id="bench-1",
        permissions=("read",),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        reviewed_by="reviewer",
    )
    assert_access_grant_valid(
        grant,
        actor_id="alice",
        domain=DataDomain.BENCHMARK,
        resource_id="bench-1",
        permission="read",
    )
    with pytest.raises(DataGovernanceError, match="DAT-005"):
        assert_access_grant_valid(
            grant,
            actor_id="alice",
            domain=DataDomain.BENCHMARK,
            resource_id="bench-1",
            permission="write",
        )


def test_dat006_008_retention_and_tombstone() -> None:
    policies = [
        RetentionPolicy(
            data_class=dc,
            retention_days=30,
            deletion_procedure="secure_delete",
            legal_hold_supported=True,
            export_procedure="export_v1",
            derived_data_procedure="cascade_mark",
        )
        for dc in DataClass
    ]
    coverage = require_retention_coverage(policies)
    assert coverage["policy_count"] == len(DataClass)
    tomb = require_deletion_tombstone(
        EvidenceTombstone(
            bundle_id="b1",
            deleted_at=datetime.now(timezone.utc),
            deletion_reason="subject_request",
            prior_manifest_digest="a" * 64,
            actor_id="dpo",
        )
    )
    assert tomb["complete_bundle"] is False
    with pytest.raises(DataGovernanceError, match="DAT-008"):
        require_deletion_tombstone(None)


def test_dat009_010_memory_deletion_and_regulatory() -> None:
    graph = RepairMemoryGraph()
    graph.add(RepairMemoryNode(memory_id="src", source_id="case-1"))
    graph.add(
        RepairMemoryNode(memory_id="derived", source_id="case-1", derived_from="src")
    )
    payload = delete_source_and_propagate(
        graph,
        source_memory_id="src",
        actor_id="ops",
        reason="source_erasure",
    )
    assert payload["propagation_count"] == 2
    refuse_orphan_derived_after_source_deletion(graph, source_memory_id="src")
    attrs = RegulatoryPolicyAttributes(
        cross_border_allowed=True,
        allowed_regions=("us", "eu"),
        regulated_domain=True,
        regulated_domain_id="health",
        human_subject=True,
        human_subject_protocol_id="irb-1",
    )
    enforce_regulatory_policy_attributes(
        attrs,
        DataHandlingContext(
            region="eu",
            crosses_border=True,
            regulated_domain=True,
            regulated_domain_id="health",
            involves_human_subjects=True,
            human_subject_protocol_id="irb-1",
        ),
    )
    with pytest.raises(DataGovernanceError, match="DAT-010"):
        enforce_regulatory_policy_attributes(
            attrs,
            DataHandlingContext(
                region="apac",
                crosses_border=True,
                regulated_domain=False,
            ),
        )


# --- OPS ---


def test_ops001_002_003_011_slos_independence_failsafe() -> None:
    slos = [
        ControlPlaneSLO(
            dimension=dim,
            objective=f"{dim} ok",
            threshold="99%",
            measurement_window="30d",
        )
        for dim in (
            "availability",
            "evidence_capture",
            "cancellation",
            "policy_decision",
            "containment",
            "recovery",
        )
    ]
    assert require_published_control_plane_slos(slos)["slo_count"] == 6
    ks = KillSwitch()
    indep = refuse_analytics_dependency_for_critical_path(
        analytics_available=False,
        path="kill_switch",
        kill_switch=ks,
        trial_id="t1",
        run_id="r1",
    )
    assert indep["critical_path_operable"] is True
    degraded = DegradedModeDeclaration(
        mode_id="storage-degraded",
        trigger=FailSafeTrigger.STORAGE_EXHAUSTION,
        disabled_claim_ids=("CLM-STRONG",),
        disabled_intervention_ids=("mutate_prod",),
        rationale="storage full",
    )
    responses = [
        FailSafeResponse(
            trigger=trigger,
            safe_action="halt_and_preserve",
            evidence_preserved=True,
            unauthorized_effects_blocked=True,
            degraded_mode=degraded if trigger is FailSafeTrigger.STORAGE_EXHAUSTION else None,
        )
        for trigger in FailSafeTrigger
    ]
    assert require_fail_safe_coverage(responses)["response_count"] == len(FailSafeTrigger)
    require_degraded_mode_declaration(degraded)
    with pytest.raises(OperationsError, match="OPS-011"):
        refuse_undeclared_claim_under_degraded_mode(degraded, claim_id="CLM-STRONG")


def test_ops004_through_012_resilience_family() -> None:
    quotas = [
        ResourceQuota(
            scope=scope,
            scope_id=f"{scope.value}-1",
            max_concurrent=2,
            max_queue_depth=10,
        )
        for scope in QuotaScope
    ]
    require_backpressure_quotas(quotas)
    controller = BackpressureController()
    for q in quotas:
        controller.register(q)
    controller.admit(scope=QuotaScope.TENANT, scope_id="tenant-1")
    controller.admit(scope=QuotaScope.TENANT, scope_id="tenant-1")
    with pytest.raises(OperationsError, match="OPS-004"):
        controller.admit(scope=QuotaScope.TENANT, scope_id="tenant-1")

    require_qualified_release_rollback(
        QualificationRollbackPlan(
            release_id="rel-1",
            rollback_procedure="revert_manifest",
            revocation_procedure="revoke_claim",
            prior_qualification_id="qual-0",
        )
    )
    require_shadow_canary_controls(
        ShadowCanaryControls(
            mode="canary",
            stop_conditions=("error_budget_burn",),
            automatic_rollback_triggers=("containment_fail",),
        )
    )
    require_incident_response(
        IncidentResponseAction(
            preserve_evidence=True,
            revoke_capabilities=True,
            notify_owners=True,
            promote_validated_regressions=True,
            incident_id="inc-1",
            owner_ids=("oncall",),
        )
    )
    require_drift_monitoring_coverage(
        [
            "provider_behavior",
            "model_aliases",
            "tools",
            "dependencies",
            "policies",
            "tasks",
            "telemetry",
            "costs",
            "failure_prevalence",
        ]
    )
    require_capacity_cost_model(
        CapacityCostModel(
            model_id="cap-1",
            factors={
                "worst_case_branching": 4.0,
                "retries": 3.0,
                "sandbox_startup": 2.0,
                "evidence_retention": 1.5,
                "external_provider_limits": 10.0,
            },
        )
    )
    require_disaster_recovery_drill(
        DisasterRecoveryDrill(
            drill_id="dr-1",
            assets_exercised=(
                "control_state",
                "policies",
                "keys",
                "evidence_indices",
                "artifact_stores",
            ),
            objectives_met=True,
            unauthorized_effects=False,
            orphaned_workers=False,
            silent_evidence_loss=False,
            stale_qualifications=False,
            exercised_at=datetime.now(timezone.utc),
        )
    )
    require_live_vs_historical_dashboard_separation(
        OperationalDashboardView(
            view_id="dash-1",
            live_health={"status": "healthy"},
            historical_qualification={"qualification_id": "qual-hist"},
        )
    )
    with pytest.raises(OperationsError, match="OPS-012"):
        require_live_vs_historical_dashboard_separation(
            {
                "view_id": "bad",
                "live_health": {
                    "status": "ok",
                    "conflated_with_qualification": True,
                },
                "historical_qualification": {"qualification_id": "q"},
            }
        )


# --- HUM ---


def test_hum001_through_004_controls() -> None:
    signals = [
        OperatorSignal(
            kind=kind,
            label=kind.value,
            semantic_tag=f"kind:{kind.value}",
            visual_token=f"token-{kind.value}",
            payload_ref=f"ref-{kind.value}",
        )
        for kind in OperatorSignalKind
    ]
    assert require_operator_signal_distinction(signals)["signal_count"] == 5
    require_high_impact_approval_preview(
        HighImpactApprovalPreview(
            proposed_side_effect="restart_sandbox",
            scope="trial-1",
            reversibility="snapshot_restore",
            alternatives=("deny", "narrow_scope"),
            uncertainty="medium",
        )
    )
    require_non_approve_only_controls(
        [
            "deny",
            "narrow",
            "request_more_evidence",
            "isolate",
            "stop",
            "escalate",
            "approve",
        ]
    )
    with pytest.raises(HumanFactorsError, match="HUM-003"):
        require_non_approve_only_controls(["approve"])
    now = datetime.now(timezone.utc)
    decision = record_human_decision(
        HumanDecisionRecord(
            decision_id="dec-1",
            actor_id="op-1",
            action=OperatorControlAction.DENY,
            scope="trial-1",
            rationale="insufficient evidence",
            decided_at=now,
            expires_at=now + timedelta(hours=2),
            evidence_graph_node_id="node-1",
        )
    )
    assert decision["attributable"] is True


def test_hum005_through_009_reporting() -> None:
    digest = "b" * 64
    require_dual_channel_report(
        DualChannelReport(
            source_id="src-1",
            source_digest=digest,
            machine_readable={"source_digest": digest, "metric": 1},
            human_readable_summary="metric is 1 with limitations",
        )
    )
    registry = StableIdentifierRegistry()
    require_unique_stable_identifiers(
        registry,
        entries=[
            {"logical_key": "claim:A", "stable_id": "id-a"},
            {"logical_key": "claim:B", "stable_id": "id-b"},
        ],
    )
    with pytest.raises(HumanFactorsError, match="HUM-006"):
        registry.allocate(logical_key="claim:C", stable_id="id-a")
    require_limitations_near_positives(
        ReportWithLimitations(
            positive_metrics={"recall": 0.9},
            limitations=("lab_only",),
            capture_gaps=("cot_absent",),
            invalidated_claims=("CLM-OLD",),
            incidents=("inc-1",),
            negative_results=("null_study",),
            limitations_adjacent_to_positives=True,
        )
    )
    require_adjudicator_metrics(
        AdjudicatorMetrics(
            cohort_id="cohort-1",
            agreement_rate=0.8,
            uncertainty_rate=0.1,
            training_completion_rate=1.0,
            conflict_count=2,
            escalation_count=1,
        )
    )
    require_accessibility_validation(
        AccessibilityValidation(
            surface_id="approval-panel",
            checks={
                "keyboard_operable": True,
                "screen_reader_labels": True,
                "contrast": True,
                "focus_visible": True,
                "locale_string_externalized": True,
            },
            locales_validated=("en", "es"),
        )
    )


# --- Optional wiring ---


def test_prv_gates_wired_into_seal_path() -> None:
    record = seal_run_payload(run_id="run-prv", payload={"a": 1, "b": 2})
    assert record.provenance_gates is not None
    assert "PRV-001" in record.provenance_gates
    assert "PRV-002" in record.provenance_gates
    gates = apply_seal_provenance_gates({"x": 1}, run_id="run-2")
    assert gates["qualified"] is False
    store = SealedRunStore()
    sealed = store.seal(seal_run_payload(run_id="run-store", payload={"k": "v"}))
    assert "PRV-001" in sealed["provenance_gates"]


def _experiment_base(**overrides: object) -> ContinuumExperiment:
    base = {
        "registration": ExperimentPreregistration(
            experiment_id="exp-tick27",
            analysis_plan_id="plan-27",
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
            plan_id="plan-27",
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
                task_id="task-prod",
                source="prod-logs",
                license="internal",
                consent_status="pending",
                creation_path="production/export",
                contamination_risk="high",
                environment_digest="sha256:env",
                oracle="human",
                access_set=AccessSetKind.PRIVATE_QUALIFICATION,
                origin_kind=TaskOriginKind.NATURAL,
                derivation_origin="production_derived",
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
        "allow_without_claim_governance": True,
    }
    base.update(overrides)
    return ContinuumExperiment(**base)  # type: ignore[arg-type]


def test_bnm010_wired_into_experiment_registration() -> None:
    with pytest.raises(ProductionReviewError, match="BNM-010"):
        _experiment_base().register()
    review = ProductionDerivationReview(
        case_id="task-prod",
        privacy_reviewed=True,
        consent_reviewed=True,
        license_reviewed=True,
        reviewer_id="privacy-officer",
        rationale="approved for lab reuse",
    )
    exp = _experiment_base(production_reviews={"task-prod": review})
    registration = exp.register()
    assert "BNM-010" in registration["gates"]
    exp.inspect_outcomes()
    report = exp.build_report()
    assert "BNM-010" in report["gates"]
    assert report["qualified"] is False
