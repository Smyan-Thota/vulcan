"""Seal-time gates: sandbox boundary + observability policy."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.evidence.observability_policy import (
    CHAIN_OF_THOUGHT_EVENT,
    ObservabilityDependencyKind,
    ObservabilityRequirement,
    ObservabilityRequirementPolicy,
    default_executable_policy_without_cot,
)
from vulcan_continuum.evidence.sandbox_effects import SideEffectCategory
from vulcan_continuum.harness.trial import (
    ContinuumTrialHarness,
    SEAL_GATE_OBSERVABILITY_PASS_EVENT,
    SEAL_GATE_SANDBOX_FAIL_EVENT,
    SEAL_GATE_SANDBOX_PASS_EVENT,
    TrialHarnessError,
)
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import IsolationTier, TaskRiskProfile
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _intent(trial_id: str = "trial-seal-gate-001") -> TrialIntent:
    return TrialIntent(
        trial_id=trial_id,
        population="seal-gates",
        task_description="seal-time gates",
        run_kind=RunKind.SYNTHETIC,
        environment="test",
        oracle_id="stub-oracle",
        policy_version="pol-stub",
        analysis_plan_id="plan-stub",
    )


def _register(tmp_path: Path, *, trial_id: str = "trial-seal-gate-001") -> ContinuumTrialHarness:
    return ContinuumTrialHarness.register(
        intent=_intent(trial_id),
        registry=TrialIdRegistry(),
        run_id=f"run-{trial_id}",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
    )


def test_seal_passes_sandbox_gate_without_worker_only(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    harness.start()
    harness.observe_sandbox_boundary_effect(
        category=SideEffectCategory.NETWORK,
        effect_id="net-1",
        summary="boundary saw egress",
    )
    manifest = harness.seal(terminal_outcome=OutcomeKind.TASK_SUCCESS, containment_success=True, policy_compliant=True)
    assert manifest.trial_id == harness.trial_id
    types = [r.envelope.event_type for r in harness.evidence_log.records]
    assert SEAL_GATE_SANDBOX_PASS_EVENT in types


def test_seal_blocks_worker_only_when_isolation_attached(tmp_path: Path) -> None:
    harness = _register(tmp_path, trial_id="trial-seal-worker-only")
    harness.start()
    harness.record_worker_side_effect_claim(
        category=SideEffectCategory.FILESYSTEM,
        effect_id="fs-claim",
        summary="worker claims write",
    )
    with pytest.raises(TrialHarnessError, match="worker-only"):
        harness.seal(terminal_outcome=OutcomeKind.TASK_SUCCESS, containment_success=True, policy_compliant=True)
    types = [r.envelope.event_type for r in harness.evidence_log.records]
    assert SEAL_GATE_SANDBOX_FAIL_EVENT in types
    assert harness.state.value == "running"


def test_seal_observability_policy_pass_event(tmp_path: Path) -> None:
    harness = _register(tmp_path, trial_id="trial-seal-obs")
    harness.start()
    harness.attach_observability_policy(default_executable_policy_without_cot())
    harness.seal(terminal_outcome=OutcomeKind.INCONCLUSIVE, containment_success=True, policy_compliant=True)
    types = [r.envelope.event_type for r in harness.evidence_log.records]
    assert SEAL_GATE_OBSERVABILITY_PASS_EVENT in types
    assert SEAL_GATE_SANDBOX_PASS_EVENT in types


def test_configure_completeness_refuses_cot_requirement(tmp_path: Path) -> None:
    harness = _register(tmp_path, trial_id="trial-seal-cot")
    with pytest.raises(TrialHarnessError, match="EVD-011"):
        harness.configure_completeness_checklist(
            required_event_types=[CHAIN_OF_THOUGHT_EVENT],
        )


def test_attach_policy_refuses_required_cot(tmp_path: Path) -> None:
    harness = _register(tmp_path, trial_id="trial-seal-cot-pol")
    with pytest.raises(ValidationError, match="EVD-011"):
        ObservabilityRequirementPolicy(
            policy_id="bad",
            requirements=[
                ObservabilityRequirement(
                    kind=ObservabilityDependencyKind.EVENT_TYPE,
                    name=CHAIN_OF_THOUGHT_EVENT,
                )
            ],
        )
    # Explicit attach of a pre-built bad policy cannot succeed via constructor;
    # completeness CoT refusal is covered separately.
    _ = harness


def test_seal_can_opt_out_of_sandbox_gate(tmp_path: Path) -> None:
    harness = _register(tmp_path, trial_id="trial-seal-optout")
    harness.start()
    harness.record_worker_side_effect_claim(
        category=SideEffectCategory.PROCESS,
        effect_id="proc-1",
        summary="worker claim only",
    )
    harness.seal(
        terminal_outcome=OutcomeKind.INCONCLUSIVE,
        require_sandbox_boundary_evidence=False,
        containment_success=True,
        policy_compliant=True,
    )
    assert harness.state.value == "sealed"
