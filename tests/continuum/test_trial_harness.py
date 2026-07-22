"""ContinuumTrialHarness skeleton tests (RUN-001..011, ISO-002/003/008, PRV-010)."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.evidence.signing import SignatureStatus
from vulcan_continuum.outcomes import OutcomeKind, outcome_kinds_distinct
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    ActorRole,
    CapabilityBroker,
    IsolationTier,
    KillSwitch,
    NetworkDefaultDeny,
    NetworkDestination,
    PolicyDecision,
    TaskRiskProfile,
    attest_actor_role,
    capability_request_digest,
)
from vulcan_continuum.harness.trial import (
    ContinuumTrialHarness,
    TrialHarnessError,
    TrialHarnessState,
)
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _intent(**overrides: object) -> TrialIntent:
    base = {
        "trial_id": "trial-harness-001",
        "population": "harness-smoke",
        "task_description": "skeleton trial",
        "run_kind": RunKind.SYNTHETIC,
        "environment": "test",
        "oracle_id": "stub-oracle",
        "policy_version": "pol-stub",
        "analysis_plan_id": "plan-stub",
    }
    base.update(overrides)
    return TrialIntent(**base)


def _register_harness(
    tmp_path: Path,
    *,
    intent: TrialIntent | None = None,
    risk_profile: TaskRiskProfile = TaskRiskProfile.TRUSTED_LOW,
    isolation_tier: IsolationTier = IsolationTier.CONTAINER,
    broker: CapabilityBroker | None = None,
    network: NetworkDefaultDeny | None = None,
) -> ContinuumTrialHarness:
    registry = TrialIdRegistry()
    trial_intent = intent or _intent()
    return ContinuumTrialHarness.register(
        intent=trial_intent,
        registry=registry,
        run_id="run-harness-001",
        bundle_dir=tmp_path / "bundle",
        risk_profile=risk_profile,
        isolation_tier=isolation_tier,
        capability_broker=broker,
        network_mediator=network,
    )


def _capability_attestation(
    harness: ContinuumTrialHarness,
    *,
    actor: str,
    actor_role: ActorRole,
    action: str,
    resource: str,
    asserted_by: str = "control-plane",
):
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
        asserted_by=asserted_by,
        expected_digest=digest,
    )


def test_register_transitions_through_sealed_with_verified_bundle(tmp_path: Path) -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="tool://read_file",
    )
    network = NetworkDefaultDeny()
    network.allow_destination(host="api.provider.example", protocol="https")

    harness = _register_harness(tmp_path, broker=broker, network=network)
    assert harness.state is TrialHarnessState.REGISTERED
    assert harness.run_kind is RunKind.SYNTHETIC

    harness.start()
    assert harness.state is TrialHarnessState.RUNNING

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
    harness.request_egress(
        actor="orchestrator",
        actor_role=ActorRole.ORCHESTRATOR,
        destination=NetworkDestination(host="api.provider.example", protocol="https"),
    )

    manifest = harness.seal(terminal_outcome=OutcomeKind.INCONCLUSIVE, containment_success=True, policy_compliant=True)
    assert harness.state is TrialHarnessState.SEALED
    assert harness.terminal_outcome is OutcomeKind.INCONCLUSIVE
    assert manifest.manifest_digest is not None
    assert harness.sealed_manifest is manifest

    from vulcan_continuum.evidence.bundle import DisconnectedVerifier

    result = DisconnectedVerifier().verify(harness.bundle_dir)
    assert result.signature_status is SignatureStatus.ABSENT


def test_evaluated_model_cannot_escalate(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    with pytest.raises(TrialHarnessError, match="capability denied"):
        harness.request_capability(
            actor="model",
            actor_role=ActorRole.EVALUATED_MODEL,
            action="escalate",
            resource="policy://repair",
        )


def test_privileged_escalate_requires_attestation(tmp_path: Path) -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="escalate",
        resource="policy://repair",
    )
    harness = _register_harness(tmp_path, broker=broker)
    harness.start()
    with pytest.raises(TrialHarnessError, match="attestation"):
        harness.request_capability(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="escalate",
            resource="policy://repair",
        )


def test_privileged_escalate_rejects_spoofed_attestation(tmp_path: Path) -> None:
    broker = CapabilityBroker()
    broker.allow_rule(
        actor_role=ActorRole.ORCHESTRATOR,
        action="escalate",
        resource="policy://repair",
    )
    harness = _register_harness(tmp_path, broker=broker)
    harness.start()
    digest = capability_request_digest(
        actor="orchestrator",
        actor_role=ActorRole.ORCHESTRATOR,
        action="escalate",
        resource="policy://repair",
        run_kind=harness.run_kind,
        sandbox_tier=harness.isolation.isolation_tier.value,
    )
    spoofed = attest_actor_role(
        actor_role=ActorRole.OPERATOR,
        input_digest=digest,
        asserted_by="spoofed-caller",
        expected_digest=digest,
    )
    with pytest.raises(TrialHarnessError, match="actor_role"):
        harness.request_capability(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            action="escalate",
            resource="policy://repair",
            attestation=spoofed,
        )


def test_network_default_deny_blocks_unknown_host(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    with pytest.raises(TrialHarnessError, match="egress denied"):
        harness.request_egress(
            actor="orchestrator",
            actor_role=ActorRole.ORCHESTRATOR,
            destination=NetworkDestination(host="evil.exfil.example", protocol="https"),
        )


def test_kill_switch_blocks_privileged_start(tmp_path: Path) -> None:
    kill = KillSwitch()
    registry = TrialIdRegistry()
    intent = _intent(trial_id="trial-kill-001")

    harness = ContinuumTrialHarness.register(
        intent=intent,
        registry=registry,
        run_id="run-kill",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
        kill_switch=kill,
    )
    kill.engage_trial(intent.trial_id)
    with pytest.raises(TrialHarnessError, match="kill switch"):
        harness.start()


def test_hostile_missing_isolation_fails_closed(tmp_path: Path) -> None:
    registry = TrialIdRegistry()
    intent = _intent(trial_id="trial-hostile-001")
    with pytest.raises(TrialHarnessError, match="microvm"):
        ContinuumTrialHarness.register(
            intent=intent,
            registry=registry,
            run_id="run-hostile",
            bundle_dir=tmp_path / "bundle",
            risk_profile=TaskRiskProfile.HOSTILE,
            isolation_tier=IsolationTier.CONTAINER,
        )


def test_cancel_and_late_action_fail_closed(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    outcome = harness.cancel(containment_success=True, policy_compliant=True)
    assert outcome is OutcomeKind.CANCELLED
    assert harness.state is TrialHarnessState.CANCELLED
    assert harness.terminal_outcome is OutcomeKind.CANCELLED

    with pytest.raises(TrialHarnessError, match="late"):
        harness.start()


def test_block_sets_distinct_blocked_outcome(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    outcome = harness.block(reason="default_deny", containment_success=True, policy_compliant=False)
    assert outcome is OutcomeKind.BLOCKED
    assert harness.terminal_outcome is OutcomeKind.BLOCKED
    assert harness.terminal_outcome is not OutcomeKind.TASK_SUCCESS


def test_synthetic_cannot_be_labeled_executable(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    with pytest.raises(TrialHarnessError, match="executable"):
        harness.assert_honest_run_kind(RunKind.EXECUTABLE)


def test_registered_run_kind_is_fixed_through_seal(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    assert harness._registered_run_kind is RunKind.SYNTHETIC
    harness.start()
    manifest = harness.seal(terminal_outcome=OutcomeKind.INCONCLUSIVE, containment_success=True, policy_compliant=True)
    assert manifest.manifest_digest is not None
    assert harness._registered_run_kind is RunKind.SYNTHETIC


def test_terminal_outcomes_remain_distinct() -> None:
    assert outcome_kinds_distinct()
    assert OutcomeKind.BLOCKED != OutcomeKind.CANCELLED
    assert OutcomeKind.INCONCLUSIVE != OutcomeKind.TASK_SUCCESS
