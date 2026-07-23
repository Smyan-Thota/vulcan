"""Wave-0 tick 37: independent reproduction clear gate refuses stub evidence."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vulcan_continuum.qualification import (
    INDEPENDENT_REPRODUCTION_BLOCKER_ID,
    QualificationReadinessError,
    ReproductionAttempt,
    ReproductionRegistry,
    clear_independent_reproduction_with_evidence,
    qualification_blockers,
    readiness_still_blocked_after_reproduction_recordings,
    record_stub_reproduction_attempt,
)


def test_recordings_do_not_clear_reproduction_blocker() -> None:
    registry = ReproductionRegistry()
    record_stub_reproduction_attempt(
        registry,
        attempt_id="rp-1",
        access_policy_id="pol-1",
        sealed_fixture_digest="fix",
        independent_lab_id="lab-a",
        reproduction_passed=True,
    )
    blockers = readiness_still_blocked_after_reproduction_recordings(registry)
    assert INDEPENDENT_REPRODUCTION_BLOCKER_ID in {b.blocker_id for b in blockers}
    assert registry.summary()["clears_independent_reproduction_blocker"] is False


def test_clear_reproduction_refuses_empty_and_stub() -> None:
    registry = ReproductionRegistry()
    with pytest.raises(QualificationReadinessError, match="no_independent_reproduction") as exc:
        clear_independent_reproduction_with_evidence(registry)
    assert exc.value.reason == "reproduction_evidence_incomplete"
    assert "wave0_stub_refuses_clear" in str(exc.value)

    registry.record(
        ReproductionAttempt(
            attempt_id="rp-complete",
            challenge_id="sealed-challenge",
            recorded_at=datetime.now(timezone.utc),
            access_policy_id="pol-1",
            sealed_fixture_digest="fix",
            independent_lab_id="lab-a",
            reproduction_passed=True,
        )
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear") as exc2:
        clear_independent_reproduction_with_evidence(
            registry,
            evidence={
                "sealed_challenge_attested": True,
                "independent_lab_digest": "lab",
                "access_policy_digest": "pol",
            },
        )
    assert exc2.value.reason == "reproduction_evidence_incomplete"
    live = {b.blocker_id for b in qualification_blockers()}
    assert INDEPENDENT_REPRODUCTION_BLOCKER_ID in live
    assert len(live) == 6


def test_blocker_constant_matches_checklist() -> None:
    assert INDEPENDENT_REPRODUCTION_BLOCKER_ID == "no_independent_reproduction"
    assert any(
        b.blocker_id == INDEPENDENT_REPRODUCTION_BLOCKER_ID for b in qualification_blockers()
    )
