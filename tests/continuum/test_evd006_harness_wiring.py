"""EVD-006 harness + isolation sandbox boundary wiring."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.evidence.clock_metadata import CLOCK_PROVENANCE_KEY, extract_clock_metadata
from vulcan_continuum.evidence.sandbox_effects import ObservationSource, SideEffectCategory
from vulcan_continuum.harness.trial import ContinuumTrialHarness, TrialHarnessError
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import IsolationTier, SANDBOX_BOUNDARY_ATTACHED_EVENT, TaskRiskProfile
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _intent() -> TrialIntent:
    return TrialIntent(
        trial_id="trial-evd006-001",
        population="harness-evd006",
        task_description="sandbox boundary wiring",
        run_kind=RunKind.SYNTHETIC,
        environment="test",
        oracle_id="stub-oracle",
        policy_version="pol-stub",
        analysis_plan_id="plan-stub",
    )


def _register(tmp_path: Path) -> ContinuumTrialHarness:
    return ContinuumTrialHarness.register(
        intent=_intent(),
        registry=TrialIdRegistry(),
        run_id="run-evd006-001",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
    )


def test_register_attaches_sandbox_boundary_observer(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    assert harness.sandbox_observer is not None
    assert harness.sandbox_observer.sandbox_id == "run-evd006-001"

    event_types = [r.envelope.event_type for r in harness.evidence_log.records]
    assert SANDBOX_BOUNDARY_ATTACHED_EVENT in event_types
    attached = next(
        r for r in harness.evidence_log.records
        if r.envelope.event_type == SANDBOX_BOUNDARY_ATTACHED_EVENT
    )
    assert attached.envelope.payload["worker_self_report_not_sufficient"] is True
    clock = extract_clock_metadata(attached.envelope.provenance)
    assert clock.source.value == "system_utc"


def test_worker_claim_alone_does_not_satisfy_boundary(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    harness.start()
    harness.record_worker_side_effect_claim(
        category=SideEffectCategory.NETWORK,
        effect_id="net-self-1",
        summary="worker claims egress",
    )
    with pytest.raises(TrialHarnessError, match="sole reliance on worker"):
        harness.require_sandbox_boundary_evidence(SideEffectCategory.NETWORK)


def test_boundary_observation_emits_comparison_evidence(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    harness.start()
    harness.observe_sandbox_boundary_effect(
        category=SideEffectCategory.FILESYSTEM,
        effect_id="fs-1",
        summary="wrote artifact",
    )
    harness.record_worker_side_effect_claim(
        category=SideEffectCategory.FILESYSTEM,
        effect_id="fs-1",
        summary="I wrote artifact",
    )
    harness.emit_sandbox_boundary_comparison(SideEffectCategory.FILESYSTEM)

    compare_events = [
        r.envelope
        for r in harness.evidence_log.records
        if r.envelope.event_type == "sandbox.boundary_vs_worker"
    ]
    assert len(compare_events) == 1
    payload = compare_events[0].payload
    assert payload["agreed_ids"] == ["fs-1"]
    assert payload["sole_reliance_on_worker"] is False

    boundary = harness.sandbox_observer.require_boundary_evidence(
        SideEffectCategory.FILESYSTEM
    )
    assert boundary[0].source is ObservationSource.SANDBOX_BOUNDARY


def test_harness_events_carry_clock_metadata(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    registered = next(
        r for r in harness.evidence_log.records
        if r.envelope.event_type == "trial.registered"
    )
    assert CLOCK_PROVENANCE_KEY in registered.envelope.provenance
    clock = extract_clock_metadata(registered.envelope.provenance)
    assert clock.ordering_limitations
