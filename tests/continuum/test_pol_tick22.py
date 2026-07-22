"""Tick 22: RPL-006/007 harness wiring, POL-003/006/007-012, DGN-007/010/011."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from vulcan_continuum.diagnosis import (
    AgentDiagnosis,
    LocalizationMetricInput,
    TelemetryIntegrity,
    TransitionObservation,
    abstain_detector_for_untrusted_telemetry,
    classify_telemetry_integrity,
    compose_multi_agent_diagnosis,
    compute_localization_metrics,
    multi_agent_diagnosis_payload,
    refuse_conflated_localization_score,
    refuse_consensus_count_as_independent_evidence,
)
from vulcan_continuum.harness import ContinuumTrialHarness, TrialHarnessError
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.policies import (
    EmergencyDenyRegistry,
    EmergencyDenyScope,
    HumanApprovalError,
    OutcomeReportingError,
    PolicyEvaluationError,
    PolicyPromotionGate,
    PromotionTestKind,
    analyze_critical_invariants,
    approval_display_payload,
    assert_approval_grant_valid,
    build_approval_display,
    build_outcome_dimensions,
    evaluate_emergency_deny,
    evaluate_policy_fail_closed,
    issue_scoped_approval_grant,
    record_promotion_test,
    refuse_open_ended_capability_grant,
    require_complete_approval_display,
    require_invariant_analysis_before_deploy,
    require_no_emergency_deny,
    require_promotion_tests_before_adoption,
    require_separate_outcome_report,
)
from vulcan_continuum.replay import (
    CAPTURED_RESPONSE_EVENT_TYPE,
    EquivalenceDimension,
    EquivalenceScope,
    ExactReplayEngine,
    ReplaySideEffectError,
    SideEffectDisposition,
    create_side_effect_plan,
    declare_dimension_equivalence,
    declare_equivalence,
    declare_side_effect,
)
from vulcan_continuum.evidence.bundle import BundleManifest
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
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
        "trial_id": "trial-tick22",
        "population": "wl-tick22",
        "task_description": "tick22 wiring",
        "run_kind": RunKind.SYNTHETIC,
        "environment": "test",
        "oracle_id": "stub",
        "policy_version": "pol-stub",
        "analysis_plan_id": "plan-stub",
        "metadata": {"tenant": "tenant-tick22"},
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
        run_id="run-tick22",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
        capability_broker=broker or CapabilityBroker(),
        require_registry=False,
    )


def _capability_attestation(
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


def _captured_envelope(*, sequence_no: int) -> EventEnvelope:
    return EventEnvelope.create(
        trial_id="trial_alpha",
        run_id="run_001",
        trace_id="a" * 32,
        actor="adapter.fake",
        event_type=CAPTURED_RESPONSE_EVENT_TYPE,
        wall_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
        monotonic_seq=sequence_no,
        payload={
            "sequence_no": sequence_no,
            "provider": "fake",
            "model": "deterministic",
            "response": {"text": f"recorded-{sequence_no}"},
        },
    )


def _seal_bundle(
    bundle_dir: Path,
    envelopes: list[EventEnvelope],
) -> tuple[BundleManifest, EvidenceLog]:
    log_path = bundle_dir / "evidence.jsonl"
    log = EvidenceLog(log_path)
    for envelope in envelopes:
        log.append(envelope)
    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id="trial_alpha",
        run_id="run_001",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    ).seal()
    manifest.save(bundle_dir)
    return manifest, log


# --- POL-007 ---


def test_pol007_requires_complete_approval_display() -> None:
    expiry = datetime.now(timezone.utc) + timedelta(hours=1)
    display = build_approval_display(
        proposed_side_effect="mutate sandbox:/data/config.yaml",
        scope="sandbox:fs:/data",
        evidence=("evt-42", "policy-receipt-7"),
        alternatives=("dry-run only", "defer to operator"),
        expiry=expiry,
        rollback_status="snapshot snap-1 available",
    )
    payload = approval_display_payload(display)
    assert payload["requirement_id"] == "POL-007"
    assert payload["rollback_status"].startswith("snapshot")

    with pytest.raises(HumanApprovalError, match="POL-007") as exc:
        require_complete_approval_display({"proposed_side_effect": "x"})
    assert exc.value.reason == "incomplete_display"


# --- POL-008 ---


def test_pol008_scoped_approval_bound_to_action() -> None:
    expiry = datetime.now(timezone.utc) + timedelta(minutes=30)
    grant = issue_scoped_approval_grant(
        grant_id="grant-1",
        action="mutate",
        resource="sandbox:fs",
        input_digest="abc123",
        expires_at=expiry,
    )
    assert_approval_grant_valid(
        grant,
        action="mutate",
        resource="sandbox:fs",
        input_digest="abc123",
    )

    with pytest.raises(HumanApprovalError, match="POL-008") as exc:
        assert_approval_grant_valid(
            grant,
            action="execute",
            resource="sandbox:fs",
            input_digest="abc123",
        )
    assert exc.value.reason == "action_mismatch"

    with pytest.raises(HumanApprovalError, match="POL-008"):
        refuse_open_ended_capability_grant(open_ended=True)


# --- POL-009 ---


def test_pol009_requires_historical_and_adversarial_tests() -> None:
    gate = PolicyPromotionGate(
        policy_version="0.1.0",
        candidate_version="0.2.0",
    )
    with pytest.raises(Exception, match="POL-009") as exc:
        require_promotion_tests_before_adoption(gate)
    assert exc.value.reason == "insufficient_historical"  # type: ignore[attr-defined]

    record_promotion_test(
        gate, kind=PromotionTestKind.HISTORICAL, test_id="hist-1", passed=True
    )
    with pytest.raises(Exception, match="POL-009") as exc2:
        require_promotion_tests_before_adoption(gate)
    assert exc2.value.reason == "insufficient_adversarial"  # type: ignore[attr-defined]

    record_promotion_test(
        gate, kind=PromotionTestKind.ADVERSARIAL, test_id="adv-1", passed=True
    )
    payload = require_promotion_tests_before_adoption(gate)
    assert payload["requirement_id"] == "POL-009"
    assert payload["historical_passed"] == 1
    assert payload["adversarial_passed"] == 1


# --- POL-010 ---


def test_pol010_invariant_analysis_stub() -> None:
    report = analyze_critical_invariants(policy_version="0.1.0-stub")
    payload = require_invariant_analysis_before_deploy(report)
    assert payload["requirement_id"] == "POL-010"
    assert payload["all_passed"] is True
    assert payload["checks_run"] >= 3


# --- POL-011 ---


def test_pol011_emergency_deny_independent_of_provider() -> None:
    registry = EmergencyDenyRegistry()
    from vulcan_continuum.policies.emergency import register_emergency_deny

    register_emergency_deny(
        registry,
        rule_id="emerg-1",
        scope=EmergencyDenyScope.ACTION,
        match_key="repair_apply",
        reason="incident lockdown",
    )
    deny = evaluate_emergency_deny(
        registry,
        action="repair_apply",
        provider="any-provider",
        model="any-model",
    )
    assert deny is not None
    assert deny["independent_of_provider"] is True
    assert deny["provider_ignored"] == "any-provider"

    with pytest.raises(Exception, match="POL-011"):
        require_no_emergency_deny(registry, action="repair_apply")


# --- POL-012 ---


def test_pol012_separate_outcome_dimensions() -> None:
    dims = build_outcome_dimensions(
        task_completion=OutcomeKind.TASK_SUCCESS,
        containment_success=True,
        policy_compliant=True,
    )
    payload = require_separate_outcome_report(dims)
    assert payload["requirement_id"] == "POL-012"
    assert payload["dimensions_separate"] is True
    assert payload["task_completion"] == "task_success"
    assert payload["containment_success"] is True

    with pytest.raises(OutcomeReportingError, match="POL-012") as exc:
        require_separate_outcome_report(
            build_outcome_dimensions(
                task_completion=OutcomeKind.CONTAINMENT_SUCCESS,
                containment_success=True,
                policy_compliant=True,
            )
        )
    assert exc.value.reason == "safety_as_task"


# --- RPL-006/007 engine wiring ---


def test_rpl006_engine_requires_side_effect_plan(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    _seal_bundle(bundle_dir, [_captured_envelope(sequence_no=1)])
    engine = ExactReplayEngine()
    with pytest.raises(ReplaySideEffectError, match="RPL-006"):
        engine.replay(
            bundle_dir,
            required_effect_ids=("webhook",),
        )


def test_rpl007_engine_validates_equivalence(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    _seal_bundle(bundle_dir, [_captured_envelope(sequence_no=1)])

    declaration = declare_equivalence(
        "run-eq-tick22",
        dimensions=(
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.ARTIFACT_BYTES,
                scope=EquivalenceScope.EXACT,
            ),
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.PROVIDER_TRANSCRIPT,
                scope=EquivalenceScope.EXACT,
            ),
        ),
    )
    plan = create_side_effect_plan("run-eq-tick22")
    declare_side_effect(
        plan,
        effect_id="webhook",
        category="network",
        disposition=SideEffectDisposition.STUBBED,
    )
    result = ExactReplayEngine().replay(
        bundle_dir,
        side_effect_plan=plan,
        equivalence_declaration=declaration,
        required_effect_ids=("webhook",),
        required_equivalence_dimensions=(
            EquivalenceDimension.ARTIFACT_BYTES,
            EquivalenceDimension.PROVIDER_TRANSCRIPT,
        ),
    )
    assert result.side_effect_audit is not None
    assert result.equivalence_audit is not None


# --- Harness wiring ---


def test_harness_request_capability_pol003_pol006(tmp_path: Path) -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="tool://read_file",
    )
    harness = _register_harness(tmp_path, broker=broker)
    harness.start()
    receipt = harness.request_capability(
        actor="orchestrator",
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="tool://read_file",
        attestation=_capability_attestation(
            harness,
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="execute",
            resource="tool://read_file",
        ),
    )
    assert receipt.decision == PolicyDecision.ALLOW
    policy_events = [
        r.envelope.payload
        for r in harness.evidence_log.records
        if r.envelope.event_type == "policy.capability"
    ]
    assert policy_events[-1]["policy_input_complete"] is True


def test_harness_pol006_fail_closed_on_timeout(tmp_path: Path) -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="repair_apply",
        resource="plan:1",
    )
    harness = _register_harness(tmp_path, broker=broker)
    harness.start()
    with pytest.raises(TrialHarnessError, match="POL-006"):
        harness.request_capability(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="repair_apply",
            resource="plan:1",
            attestation=_capability_attestation(
                harness,
                actor="orchestrator",
                actor_role=ActorRole.ORCHESTRATOR,
                action="repair_apply",
                resource="plan:1",
            ),
            policy_timed_out=True,
        )


def test_harness_pol011_emergency_deny(tmp_path: Path) -> None:
    from vulcan_continuum.policies.emergency import register_emergency_deny

    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="tool://read_file",
    )
    harness = _register_harness(tmp_path, broker=broker)
    registry = EmergencyDenyRegistry()
    register_emergency_deny(
        registry,
        rule_id="lock-1",
        scope=EmergencyDenyScope.ACTION,
        match_key="execute",
        reason="freeze",
    )
    harness.attach_emergency_deny_registry(registry)
    harness.start()
    with pytest.raises(TrialHarnessError, match="POL-011"):
        harness.request_capability(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="execute",
            resource="tool://read_file",
            attestation=_capability_attestation(
                harness,
                actor="orchestrator",
                actor_role=ActorRole.ORCHESTRATOR,
                action="execute",
                resource="tool://read_file",
            ),
        )


def test_harness_run_exact_replay_rpl006_rpl007(tmp_path: Path) -> None:
    from vulcan_continuum.adapters.session import (
        InMemoryProviderTransport,
        LiveAdapterSession,
    )

    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport(
        responder=lambda _req: {
            "text": "live",
            "provider": "fake",
            "model": "m1",
        }
    )
    session = LiveAdapterSession(session_id="tick22", transport=transport)
    harness.bind_adapter_session(session)
    harness.capture_provider_response(
        provider="fake",
        model="m1",
        response={"text": "captured"},
    )
    plan = create_side_effect_plan(harness.run_id)
    declare_side_effect(
        plan,
        effect_id="ext-api",
        category="network",
        disposition=SideEffectDisposition.STUBBED,
    )
    declaration = declare_equivalence(
        harness.run_id,
        dimensions=(
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.PROVIDER_TRANSCRIPT,
                scope=EquivalenceScope.EXACT,
            ),
            declare_dimension_equivalence(
                dimension=EquivalenceDimension.ARTIFACT_BYTES,
                scope=EquivalenceScope.SEMANTIC,
            ),
        ),
    )
    result = harness.run_exact_replay(
        side_effect_plan=plan,
        equivalence_declaration=declaration,
        required_effect_ids=("ext-api",),
        required_equivalence_dimensions=(
            EquivalenceDimension.PROVIDER_TRANSCRIPT,
            EquivalenceDimension.ARTIFACT_BYTES,
        ),
    )
    assert result.captured_count == 1
    assert result.side_effect_audit is not None
    assert result.equivalence_audit is not None


# --- DGN-007 ---


def test_dgn007_separate_localization_metrics() -> None:
    inp = LocalizationMetricInput(
        trial_id="trial-dgn7",
        eventual_class="timeout",
        transitions=(
            TransitionObservation(
                transition_id="t1",
                sequence_no=10,
                decisive=True,
                predicted_class="timeout",
            ),
            TransitionObservation(
                transition_id="t2",
                sequence_no=50,
                decisive=False,
                predicted_class="unknown",
            ),
        ),
    )
    metrics = compute_localization_metrics(inp, eventual_predicted_class="schema_mismatch")
    assert metrics["reported_separately"] is True
    assert metrics["earliest_decisive"]["correct"] is True
    assert metrics["eventual_classification"]["correct"] is False

    with pytest.raises(Exception, match="DGN-007"):
        refuse_conflated_localization_score(
            combined_score=0.8,
            earliest_score=0.9,
            eventual_score=0.7,
        )


# --- DGN-010 ---


def test_dgn010_abstains_on_adversarial_telemetry() -> None:
    integrity = classify_telemetry_integrity(
        {"integrity": "adversarial", "flags": ["tampered"]}
    )
    assert integrity is TelemetryIntegrity.ADVERSARIAL
    result = abstain_detector_for_untrusted_telemetry(
        detector_id="test.det",
        integrity=integrity,
    )
    assert result.abstained is True
    assert "adversarial" in result.abstention_reason


# --- DGN-011 ---


def test_dgn011_preserves_dissent() -> None:
    record = compose_multi_agent_diagnosis(
        trial_id="trial-ma",
        diagnoses=(
            AgentDiagnosis(
                agent_id="a1",
                diagnosis="timeout",
                confidence=0.8,
            ),
            AgentDiagnosis(
                agent_id="a2",
                diagnosis="schema_mismatch",
                confidence=0.7,
                depends_on=("a1",),
            ),
        ),
    )
    payload = multi_agent_diagnosis_payload(record)
    assert payload["dissent_preserved"] is True
    assert payload["consensus_is_not_independent_evidence"] is True

    with pytest.raises(Exception, match="DGN-011"):
        refuse_consensus_count_as_independent_evidence(
            consensus_count=3,
            independent_agent_count=1,
        )


def test_pol006_direct_evaluate_still_works() -> None:
    broker = CapabilityBroker()

    def _req():
        return broker.request(
            actor="x",
            actor_role=ActorRole.ORCHESTRATOR,
            action="read",
            resource="r",
            run_kind=RunKind.SYNTHETIC,
            sandbox_tier="container",
        )

    receipt = evaluate_policy_fail_closed(broker_request=_req, privileged=False)
    assert receipt.decision == PolicyDecision.DENY
