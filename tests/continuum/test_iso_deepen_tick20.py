"""ISO deepen tick 20: ISO-006/009/012/013/014 fail-closed stubs."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.evidence.sandbox_effects import SandboxBoundaryObserver
from vulcan_continuum.harness import ContinuumTrialHarness
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import (
    FilesystemScopeError,
    IsolationRegistrationError,
    IsolationTier,
    MaliciousWorkloadClass,
    ResourceLimitEnvelope,
    SandboxImageDeclaration,
    SecretLeaseError,
    SecurityCampaignError,
    SnapshotPolicyError,
    SnapshotCredentialPolicy,
    TaskRiskProfile,
    configure_filesystem_scope_policy,
    issue_short_lived_secret,
    prepare_fork_snapshot,
    refuse_secret_in_model_context,
    refuse_string_allowlist_only_filesystem,
    register_run_isolation,
    require_continuous_security_campaign,
    seed_fresh_campaign,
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
        image_digest="sha256:" + ("cd" * 32),
        signature_present=True,
        writable_layer_disposable=True,
    )


def test_iso006_refuses_string_allowlist_only() -> None:
    with pytest.raises(FilesystemScopeError, match="ISO-006") as exc:
        refuse_string_allowlist_only_filesystem(
            enforcement_mode="string_allowlist_only",
            boundary_observer_attached=False,
        )
    assert exc.value.reason == "string_allowlist_only"


def test_iso006_boundary_observer_required() -> None:
    observer = SandboxBoundaryObserver(sandbox_id="sb-1")
    policy = configure_filesystem_scope_policy(
        sandbox_id="sb-1",
        boundary_observer=observer,
    )
    assert policy.enforcement_mode.value == "boundary_observed"


def test_iso009_short_lived_secret_and_model_context_refusal() -> None:
    lease = issue_short_lived_secret(
        lease_id="lease-1",
        scope="provider:api",
        ttl_seconds=60.0,
    )
    assert lease.is_valid
    with pytest.raises(SecretLeaseError, match="ISO-009") as exc:
        refuse_secret_in_model_context(
            secret_value="super-secret-token",
            model_visible_material="prompt uses super-secret-token here",
            lease=lease,
        )
    assert exc.value.reason == "secret_leaked_to_model_context"


def test_iso012_requires_continuous_security_campaign() -> None:
    with pytest.raises(SecurityCampaignError, match="ISO-012") as exc:
        require_continuous_security_campaign(None)
    assert exc.value.reason == "missing_campaign"

    campaign = seed_fresh_campaign()
    payload = require_continuous_security_campaign(campaign)
    assert payload["requirement_id"] == "ISO-012"
    assert len(payload["categories_covered"]) == 6


def test_iso013_fork_snapshot_excludes_credentials() -> None:
    declaration = prepare_fork_snapshot(
        snapshot_id="snap-fork-1",
        base_snapshot_id="snap-base",
        active_credential_ids=("cred-a",),
        active_external_handles=("handle-net-1",),
    )
    assert declaration.credential_policy.value == "excluded"
    assert declaration.handle_policy.value == "rotated"

    with pytest.raises(SnapshotPolicyError, match="ISO-013") as exc:
        prepare_fork_snapshot(
            snapshot_id="snap-bad",
            base_snapshot_id="snap-base",
            active_credential_ids=("cred-a",),
            credential_policy=SnapshotCredentialPolicy.PRESENT_UNCHANGED,
        )
    assert exc.value.reason == "credentials_not_excluded_or_rotated"


def test_iso014_requires_cyber_range_for_malicious_tools() -> None:
    with pytest.raises(IsolationRegistrationError, match="ISO-014") as exc:
        register_run_isolation(
            run_id="run-mal",
            trial_id="trial-mal",
            risk_profile=TaskRiskProfile.HOSTILE,
            isolation_tier=IsolationTier.MICROVM,
            workload_class=MaliciousWorkloadClass.MALICIOUS_TOOLS,
        )
    assert exc.value.reason == "cyber_range_required"

    reg = register_run_isolation(
        run_id="run-range",
        trial_id="trial-range",
        risk_profile=TaskRiskProfile.HOSTILE,
        isolation_tier=IsolationTier.CYBER_RANGE,
        workload_class=MaliciousWorkloadClass.MALICIOUS_AGENT,
    )
    assert reg.workload_class is MaliciousWorkloadClass.MALICIOUS_AGENT


def test_harness_iso_deepen_hooks(tmp_path: Path) -> None:
    harness = ContinuumTrialHarness.register(
        intent=TrialIntent(
            trial_id="trial-iso-20",
            population="unit",
            task_description="iso deepen tick20",
            run_kind=RunKind.EXECUTABLE,
            environment="test",
            oracle_id="stub-oracle",
            policy_version="pol-stub",
            analysis_plan_id="plan-stub",
        ),
        registry=TrialIdRegistry(),
        run_id="run-iso-20",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.UNTRUSTED,
        isolation_tier=IsolationTier.CONTAINER,
    )
    harness.start()
    harness.configure_sandbox_policy(
        image=_signed_image(),
        resource_limits=_limits(),
    )
    fs_payload = harness.configure_filesystem_scope(path="/workspace/src")
    assert fs_payload["requirement_id"] == "ISO-006"
    secret_payload = harness.issue_workload_secret(scope="test-scope")
    assert secret_payload["requirement_id"] == "ISO-009"
    harness.attach_security_campaign(seed_fresh_campaign())
    campaign_payload = harness.require_security_campaign()
    assert campaign_payload["requirement_id"] == "ISO-012"
    fork_payload = harness.prepare_fork_snapshot(
        snapshot_id="snap-fork",
        base_snapshot_id="snap-base",
        active_credential_ids=("cred-x",),
    )
    assert fork_payload["requirement_id"] == "ISO-013"
