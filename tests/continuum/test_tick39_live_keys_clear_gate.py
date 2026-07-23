"""Wave-0 tick 39: live provider-keys clear gate refuses stub evidence."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vulcan_continuum.qualification import (
    LIVE_PROVIDER_KEYS_BLOCKER_ID,
    LiveKeyRegistry,
    LiveKeySmokeAttempt,
    QualificationReadinessError,
    clear_live_provider_keys_with_evidence,
    qualification_blockers,
    readiness_still_blocked_after_live_key_recordings,
    record_stub_live_key_attempt,
)


def test_recordings_do_not_clear_live_keys_blocker() -> None:
    registry = LiveKeyRegistry()
    record_stub_live_key_attempt(
        registry,
        attempt_id="lk-1",
        provider="xai",
        secret_broker_path="/secrets/xai",
        smoke_passed=True,
        key_material_present=True,
    )
    blockers = readiness_still_blocked_after_live_key_recordings(registry)
    assert LIVE_PROVIDER_KEYS_BLOCKER_ID in {b.blocker_id for b in blockers}
    assert registry.summary()["clears_live_provider_keys_blocker"] is False


def test_clear_live_keys_refuses_empty_and_stub() -> None:
    registry = LiveKeyRegistry()
    with pytest.raises(QualificationReadinessError, match="live_provider_keys_absent") as exc:
        clear_live_provider_keys_with_evidence(registry)
    assert exc.value.reason == "live_keys_evidence_incomplete"
    assert "wave0_stub_refuses_clear" in str(exc.value)

    registry.record(
        LiveKeySmokeAttempt(
            attempt_id="lk-complete",
            provider="cursor",
            recorded_at=datetime.now(timezone.utc),
            secret_broker_path="/secrets/cursor",
            smoke_passed=True,
            key_material_present=True,
        )
    )
    with pytest.raises(QualificationReadinessError, match="wave0_stub_refuses_clear") as exc2:
        clear_live_provider_keys_with_evidence(
            registry,
            evidence={
                "secret_broker_attested": True,
                "live_smoke_digest": "smoke",
                "provider_presence_digest": "present",
            },
        )
    assert exc2.value.reason == "live_keys_evidence_incomplete"
    live = {b.blocker_id for b in qualification_blockers()}
    assert LIVE_PROVIDER_KEYS_BLOCKER_ID in live
    assert len(live) == 6


def test_clear_live_keys_refuses_raw_secret_fields() -> None:
    registry = LiveKeyRegistry()
    record_stub_live_key_attempt(
        registry,
        attempt_id="lk-2",
        secret_broker_path="/secrets/xai",
        smoke_passed=True,
        key_material_present=True,
    )
    with pytest.raises(QualificationReadinessError, match="refusing_raw_secret_fields") as exc:
        clear_live_provider_keys_with_evidence(
            registry,
            evidence={
                "secret_broker_attested": True,
                "live_smoke_digest": "smoke",
                "provider_presence_digest": "present",
                "api_key": "should-never-be-accepted",
            },
        )
    assert "wave0_stub_refuses_clear" in str(exc.value)


def test_blocker_constant_matches_checklist() -> None:
    assert LIVE_PROVIDER_KEYS_BLOCKER_ID == "live_provider_keys_absent"
    assert any(b.blocker_id == LIVE_PROVIDER_KEYS_BLOCKER_ID for b in qualification_blockers())
