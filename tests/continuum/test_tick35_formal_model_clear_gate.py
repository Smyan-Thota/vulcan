"""Wave-0 tick 35: formal model-check clear gate refuses stub evidence."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vulcan_continuum.qualification import (
    FORMAL_MODEL_BLOCKER_ID,
    ModelCheckRegistry,
    ModelCheckRunRecord,
    QualificationReadinessError,
    clear_formal_model_with_evidence,
    qualification_blockers,
    readiness_still_blocked_after_model_check_recordings,
    record_stub_model_check_run,
)


def test_recordings_do_not_clear_formal_blocker() -> None:
    registry = ModelCheckRegistry()
    record_stub_model_check_run(
        registry,
        run_id="mc-1",
        tool="tlc",
        tool_version="1.0",
        counterexample_linked=True,
    )
    blockers = readiness_still_blocked_after_model_check_recordings(registry)
    ids = {b.blocker_id for b in blockers}
    assert FORMAL_MODEL_BLOCKER_ID in ids
    assert registry.summary()["clears_formal_model_blocker"] is False


def test_clear_formal_model_refuses_empty_evidence() -> None:
    registry = ModelCheckRegistry()
    with pytest.raises(QualificationReadinessError, match="formal_model_not_model_checked") as exc:
        clear_formal_model_with_evidence(registry)
    assert exc.value.reason == "formal_evidence_incomplete"
    assert "no_model_check_runs_recorded" in str(exc.value)
    assert "wave0_stub_refuses_clear" in str(exc.value)
    assert any(b.blocker_id == FORMAL_MODEL_BLOCKER_ID for b in exc.value.blockers)


def test_clear_formal_model_refuses_complete_looking_stub() -> None:
    registry = ModelCheckRegistry()
    registry.record(
        ModelCheckRunRecord(
            run_id="mc-complete",
            tool="apalache",
            model_artifact="lifecycle_models.tla",
            recorded_at=datetime.now(timezone.utc),
            spec_name="Spec",
            counterexample_linked=True,
            tool_version="0.45.0",
        )
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear") as exc:
        clear_formal_model_with_evidence(
            registry,
            evidence={
                "tool_log_digest": "deadbeef",
                "model_checker_attested": True,
                "counterexample_bundle_digest": "cafe",
            },
        )
    assert exc.value.reason == "formal_evidence_incomplete"
    live = {b.blocker_id for b in qualification_blockers()}
    assert FORMAL_MODEL_BLOCKER_ID in live
    assert len(live) == 6


def test_blocker_id_constant_matches_checklist() -> None:
    assert FORMAL_MODEL_BLOCKER_ID == "formal_model_not_model_checked"
    assert any(b.blocker_id == FORMAL_MODEL_BLOCKER_ID for b in qualification_blockers())
