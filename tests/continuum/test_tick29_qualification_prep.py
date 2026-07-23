"""Wave-0 tick 29: TLA stub, hot-path wiring, qualification readiness."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.claims import Claim, ClaimRegistry, ClaimStatus
from vulcan_continuum.evaluation.analysis_plan import AnalysisPlan
from vulcan_continuum.evaluation.endpoints import ContinuumEndpoint, EndpointValue
from vulcan_continuum.evaluation.experiment import (
    ContinuumExperiment,
    ContinuumExperimentError,
)
from vulcan_continuum.evaluation.fixture_independence import FixtureTrialRecord
from vulcan_continuum.evaluation.preregistration import ExperimentPreregistration
from vulcan_continuum.evaluation.safety_bounds import RareSafetyBound
from vulcan_continuum.evaluation.sampling import SamplingDesign
from vulcan_continuum.evidence.bundle import BundleManifest
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.formal import (
    build_default_lifecycle_model,
    require_independent_lifecycle_model,
    resolve_lifecycle_model_artifact,
)
from vulcan_continuum.foundry.access_policy import AccessPolicy, AccessSetKind
from vulcan_continuum.foundry.benchmark_task import BenchmarkTask
from vulcan_continuum.foundry.production_review import (
    ProductionDerivationReview,
    ProductionReviewError,
)
from vulcan_continuum.foundry.task_origin import TaskOriginKind
from vulcan_continuum.harness import ContinuumTrialHarness
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.qualification import (
    QualificationReadinessError,
    assert_not_qualified,
    qualification_blockers,
)
from vulcan_continuum.qualification.readiness import (
    refuse_claim_qualified_transition,
    refuse_qualified_flag,
)
from vulcan_continuum.repair.verification import (
    IndependentOracleVerdict,
    OracleExecutionStatus,
    RepairVerificationError,
    refuse_hardcoded_oracle_qualification,
)
from vulcan_continuum.replay.equivalence import (
    EquivalenceDimension,
    EquivalenceError,
    EquivalenceScope,
    declare_dimension_equivalence,
    declare_equivalence,
)
from vulcan_continuum.replay.exact import CAPTURED_RESPONSE_EVENT_TYPE, ExactReplayEngine
from vulcan_continuum.replay.side_effects import (
    ReplaySideEffectError,
    SideEffectDisposition,
    create_side_effect_plan,
    declare_side_effect,
)
from vulcan_continuum.reporting import ContinuumReportCardError, build_trial_report_card
from vulcan_continuum.runtime import IsolationTier, TaskRiskProfile
from vulcan_continuum.runtime.seal_and_failover import (
    SealImmutabilityError,
    SealedRunStore,
    seal_run_payload,
)
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _claim(**overrides: object) -> Claim:
    base = {
        "claim_id": "CLM-TICK29",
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
            experiment_id="exp-tick29",
            analysis_plan_id="plan-29",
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
            plan_id="plan-29",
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


def _intent(**overrides: object) -> TrialIntent:
    base = {
        "trial_id": "trial-tick29-prv",
        "population": "wl-tick29",
        "task_description": "tick29 prv seal",
        "run_kind": RunKind.RECORDED,
        "environment": "test",
        "oracle_id": "stub",
        "policy_version": "pol-stub",
        "analysis_plan_id": "plan-stub",
        "metadata": {"tenant": "tenant-tick29"},
    }
    base.update(overrides)
    return TrialIntent(**base)  # type: ignore[arg-type]


# --- FOR-001 TLA artifact ---


def test_for001_lifecycle_tla_artifact_resolves() -> None:
    path = resolve_lifecycle_model_artifact()
    assert path.is_file()
    assert path.name == "lifecycle_models.tla"
    text = path.read_text(encoding="utf-8")
    assert "single_terminal_authority" in text
    assert "authorization_before_effect" in text
    assert "sealed_evidence_immutability" in text
    assert "cancellation" in text
    assert "retry_deduplication" in text
    assert "rollback_transitions" in text
    model = build_default_lifecycle_model()
    result = require_independent_lifecycle_model(model)
    assert Path(result["source_artifact_path"]).is_file()
    assert result["qualified"] is False


# --- ContinuumExperiment claim_governance + BNM-010 creation_path ---


def test_experiment_requires_claim_governance_unless_opt_in() -> None:
    exp = _experiment()
    with pytest.raises(ContinuumExperimentError, match="claim_governance"):
        exp.register()


def test_experiment_allow_without_claim_governance_opt_in() -> None:
    exp = _experiment(allow_without_claim_governance=True)
    exp.register()
    exp.inspect_outcomes()
    report = exp.build_report()
    assert report["qualified"] is False
    assert "CLM-governance-opt-in" in report["gates"]


def test_bnm010_triggers_on_creation_path_production() -> None:
    task = BenchmarkTask(
        task_id="task-prod-path",
        source="prod-logs",
        license="internal",
        consent_status="pending",
        creation_path="production/export/v1",
        contamination_risk="high",
        environment_digest="sha256:env",
        oracle="human",
        access_set=AccessSetKind.PRIVATE_QUALIFICATION,
        origin_kind=TaskOriginKind.NATURAL,
        # derivation_origin intentionally omitted — creation_path alone triggers.
    )
    exp = _experiment(
        benchmark_tasks=(task,),
        allow_without_claim_governance=True,
    )
    with pytest.raises(ProductionReviewError, match="BNM-010"):
        exp.register()
    review = ProductionDerivationReview(
        case_id="task-prod-path",
        privacy_reviewed=True,
        consent_reviewed=True,
        license_reviewed=True,
        reviewer_id="privacy-officer",
        rationale="lab reuse approved",
    )
    exp2 = _experiment(
        benchmark_tasks=(task,),
        production_reviews={"task-prod-path": review},
        allow_without_claim_governance=True,
    )
    reg = exp2.register()
    assert "BNM-010" in reg["gates"]


# --- PRV seal always-on ---


def test_seal_run_payload_cannot_silently_skip_prv() -> None:
    with pytest.raises(SealImmutabilityError, match="cannot silently skip"):
        seal_run_payload(
            run_id="run-skip",
            payload={"a": 1},
            require_prv_gates=False,
        )
    record = seal_run_payload(
        run_id="run-skip-test",
        payload={"a": 1},
        require_prv_gates=False,
        allow_skip_prv_gates_for_tests=True,
    )
    assert record.provenance_gates is None
    store = SealedRunStore()
    with pytest.raises(SealImmutabilityError, match="cannot silently skip"):
        store.seal(
            seal_run_payload(run_id="run-store-skip", payload={"k": 1}),
            require_prv_gates=False,
        )


def test_trial_harness_seal_runs_prv_gates(tmp_path: Path) -> None:
    harness = ContinuumTrialHarness.register(
        intent=_intent(),
        registry=TrialIdRegistry(),
        run_id="run-tick29-prv",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
        require_registry=False,
    )
    harness.start()
    harness.seal(
        terminal_outcome=OutcomeKind.TASK_SUCCESS,
        containment_success=True,
        policy_compliant=True,
    )
    assert harness._seal_prv_gates is not None
    assert "PRV-001" in harness._seal_prv_gates
    assert "PRV-002" in harness._seal_prv_gates
    assert harness._seal_prv_gates["qualified"] is False


# --- HUM-010 always-on when summary present ---


def test_hum010_always_runs_when_human_readable_summary_present() -> None:
    with pytest.raises(ContinuumReportCardError, match="HUM-010"):
        build_trial_report_card(
            trial_id="trial-hum-always",
            run_id="run-hum-always",
            trial_result_cards=[{"ADAPTER_MODE": "simulated", "status": "ok"}],
            human_readable_summary="Live execution verified in production.",
        )


# --- ExactReplayEngine declared side effects ---


def _seal_bundle_with_side_effect(bundle_dir: Path) -> None:
    bundle_dir.mkdir(parents=True, exist_ok=True)
    log_path = bundle_dir / "evidence.jsonl"
    log = EvidenceLog(log_path)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    log.append(
        EventEnvelope.create(
            trial_id="t-rpl",
            run_id="run-rpl",
            trace_id="b" * 32,
            actor="adapter.fake",
            event_type=CAPTURED_RESPONSE_EVENT_TYPE,
            wall_time=now,
            monotonic_seq=1,
            payload={
                "sequence_no": 1,
                "provider": "stub",
                "model": "m",
                "response": {"text": "ok"},
            },
        )
    )
    log.append(
        EventEnvelope.create(
            trial_id="t-rpl",
            run_id="run-rpl",
            trace_id="b" * 32,
            actor="harness",
            event_type="external.side_effect.declared",
            wall_time=now,
            monotonic_seq=2,
            payload={"effect_id": "webhook-1", "category": "network"},
        )
    )
    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id="t-rpl",
        run_id="run-rpl",
        created_at=now,
    ).seal()
    manifest.save(bundle_dir)


def test_exact_replay_requires_plan_when_side_effects_declared(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle-se"
    _seal_bundle_with_side_effect(bundle_dir)
    with pytest.raises(ReplaySideEffectError, match="RPL-006"):
        ExactReplayEngine().replay(bundle_dir)


def test_exact_replay_requires_equivalence_when_side_effects_declared(
    tmp_path: Path,
) -> None:
    bundle_dir = tmp_path / "bundle-eq"
    _seal_bundle_with_side_effect(bundle_dir)
    plan = create_side_effect_plan("run-rpl")
    declare_side_effect(
        plan,
        effect_id="webhook-1",
        category="network",
        disposition=SideEffectDisposition.STUBBED,
    )
    with pytest.raises(EquivalenceError, match="RPL-007"):
        ExactReplayEngine().replay(bundle_dir, side_effect_plan=plan)


def test_exact_replay_passes_with_plan_and_equivalence(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle-ok"
    _seal_bundle_with_side_effect(bundle_dir)
    plan = create_side_effect_plan("run-rpl")
    declare_side_effect(
        plan,
        effect_id="webhook-1",
        category="network",
        disposition=SideEffectDisposition.STUBBED,
    )
    declaration = declare_equivalence(
        "run-rpl",
        dimensions=(
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.NETWORK,
                scope=EquivalenceScope.NOT_EQUIVALENT,
                notes=("external webhook stubbed",),
            ),
        ),
    )
    result = ExactReplayEngine().replay(
        bundle_dir,
        side_effect_plan=plan,
        equivalence_declaration=declaration,
    )
    assert result.side_effect_audit is not None
    assert result.equivalence_audit is not None


# --- RPR-008 still fail-closed ---


def test_rpr008_still_refuses_hardcoded_oracle_success() -> None:
    verdict = IndependentOracleVerdict(
        plan_id="plan-1",
        oracle_id="stub",
        execution_status=OracleExecutionStatus.NOT_EXECUTED,
        passed=True,
    )
    with pytest.raises(RepairVerificationError, match="RPR-008"):
        refuse_hardcoded_oracle_qualification(verdict)


# --- Qualification readiness ---


def test_qualification_blockers_are_structured_and_nonempty() -> None:
    blockers = qualification_blockers()
    assert len(blockers) >= 4
    ids = {b.blocker_id for b in blockers}
    assert "live_provider_keys_absent" in ids
    assert "stub_oracle_only" in ids
    assert "no_chaos_drills" in ids
    payload = assert_not_qualified()
    assert payload["qualified"] is False
    assert payload["blocker_count"] == len(blockers)


def test_refuse_qualified_flag_and_claim_status() -> None:
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_flag({"qualified": True})
    with pytest.raises(QualificationReadinessError, match="QUALIFIED"):
        refuse_claim_qualified_transition(
            claim_id="CLM-TICK29",
            version="1.0.0",
            new_status=ClaimStatus.QUALIFIED,
        )
    registry = ClaimRegistry()
    registry.register(_claim())
    with pytest.raises(QualificationReadinessError, match="QUALIFIED"):
        registry.update_status("CLM-TICK29", "1.0.0", ClaimStatus.QUALIFIED)


def test_empty_blockers_allow_qualified_transition_in_hermetic_test() -> None:
    refuse_claim_qualified_transition(
        claim_id="CLM-TICK29",
        version="1.0.0",
        new_status=ClaimStatus.QUALIFIED,
        blockers=(),
        allow_empty_blockers_for_tests=True,
    )
    refuse_qualified_flag(
        {"qualified": True},
        blockers=(),
        allow_empty_blockers_for_tests=True,
    )
