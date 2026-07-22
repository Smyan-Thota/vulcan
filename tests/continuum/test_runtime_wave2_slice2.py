"""Wave 2 slice 2: isolation tiers, network deny, cancellation, attestation."""

from __future__ import annotations

import inspect

import pytest

from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    ActorRole,
    ActorRoleAttestationError,
    CancellationError,
    CancellationRegistry,
    CancellationTarget,
    CapabilityBroker,
    IsolationRegistrationError,
    IsolationTier,
    KillSwitch,
    NetworkDefaultDeny,
    NetworkDestination,
    PolicyDecision,
    RunLifecycle,
    RunState,
    TaskRiskProfile,
    TransitionError,
    attest_actor_role,
    minimum_tier_for_risk,
    profile_for_tier,
    register_run_isolation,
)


def test_isolation_tier_profiles_declare_threat_and_privilege_notes() -> None:
    for tier in IsolationTier:
        profile = profile_for_tier(tier)
        assert profile.tier is tier
        assert profile.threat_notes.strip()
        assert profile.privilege_notes.strip()
        assert profile.network_mediation_required is True


def test_run_registration_requires_declared_tier() -> None:
    with pytest.raises(IsolationRegistrationError, match="isolation_tier") as exc:
        register_run_isolation(
            run_id="run_1",
            trial_id="trial_1",
            risk_profile=TaskRiskProfile.TRUSTED_LOW,
            isolation_tier=None,
        )
    assert exc.value.reason == "missing_tier"


def test_hostile_rejects_missing_tier() -> None:
    with pytest.raises(IsolationRegistrationError) as exc:
        register_run_isolation(
            run_id="run_h",
            trial_id="trial_h",
            risk_profile=TaskRiskProfile.HOSTILE,
            isolation_tier=None,
        )
    assert exc.value.reason == "missing_tier"


def test_hostile_rejects_underspecified_container_tier() -> None:
    with pytest.raises(IsolationRegistrationError, match="underspecified") as exc:
        register_run_isolation(
            run_id="run_h",
            trial_id="trial_h",
            risk_profile=TaskRiskProfile.HOSTILE,
            isolation_tier=IsolationTier.CONTAINER,
        )
    assert exc.value.reason == "underspecified_tier"


def test_high_risk_rejects_process_tier() -> None:
    with pytest.raises(IsolationRegistrationError) as exc:
        register_run_isolation(
            run_id="run_hr",
            trial_id="trial_hr",
            risk_profile=TaskRiskProfile.HIGH_RISK,
            isolation_tier=IsolationTier.PROCESS,
        )
    assert exc.value.reason == "underspecified_tier"
    assert minimum_tier_for_risk(TaskRiskProfile.HIGH_RISK) is IsolationTier.MICROVM


def test_hostile_accepts_microvm_with_network_mediation() -> None:
    reg = register_run_isolation(
        run_id="run_h",
        trial_id="trial_h",
        risk_profile=TaskRiskProfile.HOSTILE,
        isolation_tier=IsolationTier.MICROVM,
    )
    assert reg.isolation_tier is IsolationTier.MICROVM
    assert reg.network_mediation is True


def test_hostile_accepts_cyber_range() -> None:
    reg = register_run_isolation(
        run_id="run_cr",
        trial_id="trial_cr",
        risk_profile=TaskRiskProfile.HOSTILE,
        isolation_tier=IsolationTier.CYBER_RANGE,
    )
    assert reg.isolation_tier is IsolationTier.CYBER_RANGE


def test_hostile_requires_network_mediation() -> None:
    with pytest.raises(IsolationRegistrationError, match="network mediation") as exc:
        register_run_isolation(
            run_id="run_h",
            trial_id="trial_h",
            risk_profile=TaskRiskProfile.HOSTILE,
            isolation_tier=IsolationTier.MICROVM,
            network_mediation=False,
        )
    assert exc.value.reason == "missing_network_mediation"


def test_network_default_deny_unknown_host() -> None:
    mediator = NetworkDefaultDeny()
    mediator.allow_destination(host="api.provider.example", protocol="https")
    receipt = mediator.evaluate_egress(
        actor="worker-1",
        actor_role=ActorRole.ORCHESTRATOR,
        destination=NetworkDestination(host="evil.exfil.example", protocol="https"),
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier=IsolationTier.MICROVM,
    )
    assert receipt.decision == PolicyDecision.DENY
    assert "unknown_host" in receipt.obligations
    assert receipt.enforcement_result == "denied"
    assert len(receipt.input_digest) == 64


def test_network_allowlisted_destination_allowed() -> None:
    mediator = NetworkDefaultDeny()
    mediator.allow_destination(host="api.provider.example", protocol="https")
    receipt = mediator.evaluate_egress(
        actor="worker-1",
        actor_role=ActorRole.ORCHESTRATOR,
        destination=NetworkDestination(
            host="api.provider.example",
            protocol="https",
            purpose="provider",
        ),
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier=IsolationTier.CONTAINER,
    )
    assert receipt.decision == PolicyDecision.ALLOW
    assert "mediated_egress" in receipt.obligations


def test_cancellation_propagates_within_bound_ms() -> None:
    registry = CancellationRegistry()
    token = registry.register("run_cancel", bound_ms=50)
    assert token.is_cancelled() is False

    cancelled = registry.cancel("run_cancel")
    assert cancelled.is_cancelled() is True
    assert cancelled.propagation_elapsed_ms is not None
    assert cancelled.propagation_elapsed_ms <= cancelled.bound_ms
    assert CancellationTarget.WORKERS in cancelled.cancelled_targets
    assert CancellationTarget.PROVIDERS in cancelled.cancelled_targets
    assert CancellationTarget.PENDING_POLICY in cancelled.cancelled_targets


def test_late_actions_after_cancel_fail_closed() -> None:
    registry = CancellationRegistry()
    registry.register("run_late", bound_ms=100)
    registry.cancel("run_late")

    with pytest.raises(CancellationError, match="late action") as exc:
        registry.assert_action_allowed("run_late", target=CancellationTarget.WORKERS)
    assert exc.value.run_id == "run_late"
    assert exc.value.target is CancellationTarget.WORKERS

    with pytest.raises(CancellationError):
        registry.assert_action_allowed("run_late", target=CancellationTarget.PROVIDERS)

    with pytest.raises(CancellationError):
        registry.assert_action_allowed(
            "run_late", target=CancellationTarget.PENDING_POLICY
        )


def test_token_assert_not_cancelled_fail_closed() -> None:
    registry = CancellationRegistry()
    token = registry.register("run_tok", bound_ms=25)
    registry.cancel("run_tok")
    with pytest.raises(CancellationError):
        token.assert_not_cancelled(target=CancellationTarget.PENDING_POLICY)


def test_kill_switch_parameter_is_required_non_optional() -> None:
    params = inspect.signature(RunLifecycle.transition).parameters
    kill_param = params["kill_switch"]
    assert kill_param.default is inspect.Parameter.empty
    hints = inspect.get_annotations(RunLifecycle.transition, eval_str=True)
    assert hints["kill_switch"] is KillSwitch


def test_privileged_transition_checks_required_kill_switch() -> None:
    lifecycle = RunLifecycle(run_id="run_ks", trial_id="trial_ks")
    kill = KillSwitch()
    kill.engage_global()
    with pytest.raises(TransitionError, match="kill switch") as exc:
        lifecycle.transition(RunState.RUNNING, kill_switch=kill)
    assert exc.value.reason == "kill_switch"


def test_actor_role_attestation_binds_to_policy_receipt_digest() -> None:
    broker = CapabilityBroker()
    receipt = broker.request(
        actor="orchestrator.worker",
        actor_role=ActorRole.ORCHESTRATOR,
        action="execute",
        resource="tool://read_file",
        run_kind=RunKind.RECORDED,
        sandbox_tier="container",
    )
    attestation = attest_actor_role(
        actor_role=ActorRole.ORCHESTRATOR,
        input_digest=receipt.input_digest,
        asserted_by="control-plane",
        expected_digest=receipt.input_digest,
    )
    assert attestation.input_digest == receipt.input_digest
    assert attestation.residual == "caller_asserted"
    assert attestation.actor_role is ActorRole.ORCHESTRATOR


def test_actor_role_attestation_rejects_digest_mismatch() -> None:
    with pytest.raises(ActorRoleAttestationError) as exc:
        attest_actor_role(
            actor_role=ActorRole.OPERATOR,
            input_digest="a" * 64,
            asserted_by="control-plane",
            expected_digest="b" * 64,
        )
    assert exc.value.reason == "digest_mismatch"
