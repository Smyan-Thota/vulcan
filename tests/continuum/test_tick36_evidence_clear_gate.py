"""Wave-0 tick 36: evidence completeness clear gate refuses stub evidence."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vulcan_continuum.qualification import (
    EVIDENCE_COMPLETENESS_BLOCKER_ID,
    EvidenceGateAttempt,
    EvidenceGateRegistry,
    QualificationReadinessError,
    clear_evidence_completeness_with_evidence,
    qualification_blockers,
    readiness_still_blocked_after_evidence_recordings,
    record_stub_evidence_gate_attempt,
)


def test_recordings_do_not_clear_evidence_blocker() -> None:
    registry = EvidenceGateRegistry()
    record_stub_evidence_gate_attempt(
        registry,
        attempt_id="ev-1",
        sealed_bundle_digest="abc",
        disconnected_verifier_digest="def",
        release_gate_passed=True,
    )
    blockers = readiness_still_blocked_after_evidence_recordings(registry)
    assert EVIDENCE_COMPLETENESS_BLOCKER_ID in {b.blocker_id for b in blockers}
    assert registry.summary()["clears_evidence_completeness_blocker"] is False


def test_clear_evidence_refuses_empty_and_stub() -> None:
    registry = EvidenceGateRegistry()
    with pytest.raises(QualificationReadinessError, match="evidence_completeness") as exc:
        clear_evidence_completeness_with_evidence(registry)
    assert exc.value.reason == "evidence_gate_incomplete"
    assert "wave0_stub_refuses_clear" in str(exc.value)

    registry.record(
        EvidenceGateAttempt(
            attempt_id="ev-complete",
            suite_id="release-evidence",
            recorded_at=datetime.now(timezone.utc),
            sealed_bundle_digest="sealed",
            disconnected_verifier_digest="verifier",
            release_gate_passed=True,
        )
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear") as exc2:
        clear_evidence_completeness_with_evidence(
            registry,
            evidence={
                "release_evidence_attested": True,
                "disconnected_verifier_digest": "verifier",
                "sealed_bundle_digest": "sealed",
            },
        )
    assert exc2.value.reason == "evidence_gate_incomplete"
    live = {b.blocker_id for b in qualification_blockers()}
    assert EVIDENCE_COMPLETENESS_BLOCKER_ID in live
    assert len(live) == 6


def test_blocker_constant_matches_checklist() -> None:
    assert EVIDENCE_COMPLETENESS_BLOCKER_ID == "evidence_completeness_ungated"
    assert any(b.blocker_id == EVIDENCE_COMPLETENESS_BLOCKER_ID for b in qualification_blockers())
