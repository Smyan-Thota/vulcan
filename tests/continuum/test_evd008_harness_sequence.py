"""EVD-008 unified harness evidence + capture sequence allocator."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from vulcan_continuum.harness.trial import ContinuumTrialHarness, TrialHarnessError
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import IsolationTier, TaskRiskProfile
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _register(tmp_path: Path) -> ContinuumTrialHarness:
    return ContinuumTrialHarness.register(
        intent=TrialIntent(
            trial_id="trial-evd008-001",
            population="harness-evd008",
            task_description="sequence unification",
            run_kind=RunKind.SYNTHETIC,
            environment="test",
            oracle_id="stub-oracle",
            policy_version="pol-stub",
            analysis_plan_id="plan-stub",
        ),
        registry=TrialIdRegistry(),
        run_id="run-evd008-001",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
    )


def test_harness_events_use_shared_monotonic_sequence(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    harness.start()
    harness._append_event(
        event_type="test.sequence.a",
        actor="test",
        payload={"step": "a"},
    )
    harness.capture_provider_response(
        provider="fake",
        model="m1",
        response={"text": "captured"},
    )

    seqs = [
        r.envelope.monotonic_seq
        for r in harness.evidence_log.records
        if r.envelope.monotonic_seq is not None
    ]
    assert len(seqs) == len(set(seqs))
    assert seqs == sorted(seqs)
    assert harness.evidence_sequence.peek() == max(seqs)


def test_refuse_copied_local_capture_sequence(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    harness.start()
    with pytest.raises(TrialHarnessError, match="copied local counter"):
        harness.capture_provider_response(
            provider="fake",
            model="m1",
            response={"text": "captured"},
            sequence_no=99,
        )


def test_concurrent_append_allocates_unique_sequences(tmp_path: Path) -> None:
    harness = _register(tmp_path)
    harness.start()

    def _emit(i: int) -> int:
        harness._append_event(
            event_type="test.concurrent",
            actor="test",
            payload={"i": i},
        )
        return harness.evidence_sequence.peek()

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_emit, range(50)))

    seqs = [
        r.envelope.monotonic_seq
        for r in harness.evidence_log.records
        if r.envelope.event_type == "test.concurrent"
    ]
    assert len(seqs) == 50
    assert len(set(seqs)) == 50
