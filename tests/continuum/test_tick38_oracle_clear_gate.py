"""Wave-0 tick 38: stub-oracle clear gate refuses stub evidence."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vulcan_continuum.qualification import (
    OracleExecutionAttempt,
    OracleExecutionRegistry,
    QualificationReadinessError,
    STUB_ORACLE_BLOCKER_ID,
    clear_stub_oracle_with_evidence,
    qualification_blockers,
    readiness_still_blocked_after_oracle_recordings,
    record_stub_oracle_attempt,
)


def test_recordings_do_not_clear_stub_oracle_blocker() -> None:
    registry = OracleExecutionRegistry()
    record_stub_oracle_attempt(
        registry,
        attempt_id="or-1",
        execution_status="executed",
        outside_worker_boundary=True,
        verdict_digest="v1",
    )
    blockers = readiness_still_blocked_after_oracle_recordings(registry)
    assert STUB_ORACLE_BLOCKER_ID in {b.blocker_id for b in blockers}
    assert registry.summary()["clears_stub_oracle_blocker"] is False


def test_clear_stub_oracle_refuses_empty_and_stub() -> None:
    registry = OracleExecutionRegistry()
    with pytest.raises(QualificationReadinessError, match="stub_oracle_only") as exc:
        clear_stub_oracle_with_evidence(registry)
    assert exc.value.reason == "oracle_evidence_incomplete"
    assert "wave0_stub_refuses_clear" in str(exc.value)

    registry.record(
        OracleExecutionAttempt(
            attempt_id="or-complete",
            oracle_id="real-looking",
            recorded_at=datetime.now(timezone.utc),
            execution_status="executed",
            outside_worker_boundary=True,
            verdict_digest="digest",
            hardcoded_success=False,
        )
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear") as exc2:
        clear_stub_oracle_with_evidence(
            registry,
            evidence={
                "independent_oracle_attested": True,
                "outside_boundary_digest": "bound",
                "execution_log_digest": "log",
            },
        )
    assert exc2.value.reason == "oracle_evidence_incomplete"
    live = {b.blocker_id for b in qualification_blockers()}
    assert STUB_ORACLE_BLOCKER_ID in live
    assert len(live) == 6


def test_blocker_constant_matches_checklist() -> None:
    assert STUB_ORACLE_BLOCKER_ID == "stub_oracle_only"
    assert any(b.blocker_id == STUB_ORACLE_BLOCKER_ID for b in qualification_blockers())
