"""ISO deepen: fail-closed stubs for ISO-001/004/005/007/010/011."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.harness import ContinuumTrialHarness
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    ActorRole,
    ExecutionPlane,
    IsolationPolicyError,
    IsolationTier,
    NetworkDefaultDeny,
    NetworkDestination,
    ResourceLimitEnvelope,
    SandboxImageDeclaration,
    StructuredCommand,
    StructuredExecutionError,
    TaskRiskProfile,
    assert_structured_command,
    refuse_control_plane_host_execution,
    refuse_default_host_exposures,
    refuse_shell_string_command,
    require_resource_limit_envelope,
    require_signed_immutable_sandbox_image,
)
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _limits() -> ResourceLimitEnvelope:
    return ResourceLimitEnvelope(
        cpu_cores=1.0,
        memory_mb=512,
        storage_mb=1024,
        max_processes=32,
        wall_time_seconds=60.0,
        network_egress_bytes=10_000_000,
        provider_spend_units=5.0,
        max_tool_calls=100,
    )


def _signed_image() -> SandboxImageDeclaration:
    return SandboxImageDeclaration(
        image_digest="sha256:" + ("ab" * 32),
        signature_present=True,
        writable_layer_disposable=True,
        base_immutable=True,
    )


def test_iso001_refuses_untrusted_on_control_plane_host() -> None:
    with pytest.raises(IsolationPolicyError, match="ISO-001") as exc:
        refuse_control_plane_host_execution(
            plane=ExecutionPlane.CONTROL_PLANE_HOST,
            risk_profile=TaskRiskProfile.UNTRUSTED,
            isolation_tier=IsolationTier.CONTAINER,
        )
    assert exc.value.requirement_id == "ISO-001"


def test_iso004_refuses_unsigned_image() -> None:
    with pytest.raises(IsolationPolicyError, match="ISO-004") as exc:
        require_signed_immutable_sandbox_image(
            SandboxImageDeclaration(
                image_digest="sha256:dead",
                signature_present=False,
                writable_layer_disposable=True,
            )
        )
    assert exc.value.reason == "unsigned_base_image"


def test_iso005_denies_host_exposures_by_default() -> None:
    with pytest.raises(IsolationPolicyError, match="ISO-005") as exc:
        refuse_default_host_exposures(["docker_socket", "host_mount"])
    assert exc.value.requirement_id == "ISO-005"


def test_iso007_structured_argv_ok_shell_string_refused() -> None:
    cmd = assert_structured_command(["python", "-c", "print(1)"])
    assert cmd.argv[0] == "python"
    with pytest.raises(StructuredExecutionError, match="ISO-007"):
        refuse_shell_string_command("rm -rf /")
    with pytest.raises(StructuredExecutionError, match="ISO-007"):
        assert_structured_command(
            StructuredCommand(argv=("bash", "-c", "echo hi"), shell=False)
        )


def test_iso010_requires_complete_limits() -> None:
    with pytest.raises(IsolationPolicyError, match="ISO-010"):
        require_resource_limit_envelope(None)
    with pytest.raises(IsolationPolicyError, match="ISO-010"):
        require_resource_limit_envelope(
            ResourceLimitEnvelope(
                cpu_cores=0,
                memory_mb=512,
                storage_mb=1024,
                max_processes=1,
                wall_time_seconds=1,
                network_egress_bytes=1,
                provider_spend_units=1,
                max_tool_calls=1,
            )
        )


def test_iso011_revoke_blocks_egress_even_if_guest_cleanup_fails() -> None:
    net = NetworkDefaultDeny()
    net.allow_destination(host="api.example.com")
    payload = net.revoke_all_capabilities(guest_cleanup_succeeded=False)
    assert payload["requirement_id"] == "ISO-011"
    assert net.capabilities_revoked is True
    receipt = net.evaluate_egress(
        actor="worker",
        actor_role=ActorRole.EVALUATED_MODEL,
        destination=NetworkDestination(host="api.example.com"),
        run_kind=RunKind.EXECUTABLE,
        sandbox_tier=IsolationTier.MICROVM,
    )
    assert receipt.decision.value == "deny"
    assert "capabilities_revoked" in receipt.obligations


def test_harness_sandbox_policy_and_command_hooks(tmp_path: Path) -> None:
    harness = ContinuumTrialHarness.register(
        intent=TrialIntent(
            trial_id="trial-iso-hooks",
            population="unit",
            task_description="iso deepen",
            run_kind=RunKind.EXECUTABLE,
            environment="test",
            oracle_id="stub-oracle",
            policy_version="pol-stub",
            analysis_plan_id="plan-stub",
        ),
        registry=TrialIdRegistry(),
        run_id="run-iso-hooks",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.UNTRUSTED,
        isolation_tier=IsolationTier.CONTAINER,
    )
    harness.start()
    configured = harness.configure_sandbox_policy(
        image=_signed_image(),
        resource_limits=_limits(),
        execution_plane=ExecutionPlane.SANDBOX,
        host_exposures=(),
    )
    assert "ISO-001" in configured["requirement_ids"]
    assert "ISO-010" in configured["requirement_ids"]
    accepted = harness.execute_structured_command(["echo", "ok"])
    assert accepted["status"] == "accepted_structured"
    with pytest.raises(Exception, match="ISO-007"):
        harness.execute_structured_command("echo ok")
    revoked = harness.terminate_sandbox_capabilities(guest_cleanup_succeeded=False)
    assert revoked["requirement_id"] == "ISO-011"
    assert harness.network_mediator.capabilities_revoked is True
