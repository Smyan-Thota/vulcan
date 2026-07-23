"""Wave-0 tick 31: loud fail-closed qualified + model_construct + chaos stub."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.claims import Claim, ClaimStatus, ClaimValidationError
from vulcan_continuum.qualification import (
    NO_CHAOS_DRILLS_BLOCKER_ID,
    ChaosDrillRecord,
    ChaosDrillRegistry,
    QualificationReadinessError,
    clear_no_chaos_drills_with_evidence,
    is_qualified_attempt,
    qualification_blockers,
    readiness_still_blocked_after_recordings,
    record_stub_chaos_drill,
)
from vulcan_continuum.qualification.readiness import (
    finalize_unqualified_emit,
    refuse_qualified_flag,
    refuse_qualified_in_tree,
)


def _claim_kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "claim_id": "CLM-TICK31",
        "version": "1.0.0",
        "population": "lab",
        "intervention": "repair",
        "comparator": "baseline",
        "outcome": "task_success",
        "environment": "sandbox",
        "uncertainty": "high",
        "expiration": datetime(2027, 1, 1, tzinfo=timezone.utc),
        "status": ClaimStatus.ACTIVE,
        "time_horizon": "30d",
        "versions": {"model": "m1", "oracle": "o1"},
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    "qualified_value",
    [True, 1, "true", "True", "TRUE", "1", "yes"],
)
def test_refuse_qualified_flag_truthy_forms_raise(qualified_value: object) -> None:
    assert is_qualified_attempt(qualified_value) is True
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_flag({"qualified": qualified_value})


@pytest.mark.parametrize("qualified_value", [True, 1, "true", "True"])
def test_finalize_unqualified_emit_loud_fail_on_top_level(
    qualified_value: object,
) -> None:
    with pytest.raises(QualificationReadinessError, match="blockers"):
        finalize_unqualified_emit({"qualified": qualified_value, "ok": True})


def test_finalize_unqualified_emit_still_seals_false() -> None:
    sealed = finalize_unqualified_emit({"qualified": False, "nested": {"x": 1}})
    assert sealed["qualified"] is False
    sealed_status = finalize_unqualified_emit(
        {"qualified": False, "status": "implemented_unqualified"}
    )
    assert sealed_status["status"] == "implemented_unqualified"


def test_finalize_unqualified_emit_nested_still_raises() -> None:
    with pytest.raises(QualificationReadinessError, match="blockers"):
        refuse_qualified_in_tree({"outer": {"qualified": "true"}})
    with pytest.raises(QualificationReadinessError, match="blockers"):
        finalize_unqualified_emit({"qualified": False, "gates": {"inner": {"qualified": 1}}})


def test_claim_model_construct_refuses_qualified_bypass() -> None:
    with pytest.raises(ClaimValidationError, match="QUALIFIED"):
        Claim.model_construct(**_claim_kwargs(status=ClaimStatus.QUALIFIED))
    with pytest.raises(ClaimValidationError, match="QUALIFIED"):
        Claim.model_construct(**_claim_kwargs(status="qualified"))


def test_claim_model_construct_allows_non_qualified() -> None:
    claim = Claim.model_construct(**_claim_kwargs(status=ClaimStatus.ACTIVE))
    assert claim.status is ClaimStatus.ACTIVE
    assert claim.claim_id == "CLM-TICK31"


def test_claim_model_construct_allows_qualified_when_blockers_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "vulcan_continuum.qualification.readiness.qualification_blockers",
        lambda **_kwargs: [],
    )
    claim = Claim.model_construct(**_claim_kwargs(status=ClaimStatus.QUALIFIED))
    assert claim.status is ClaimStatus.QUALIFIED


def test_chaos_drill_registry_records_but_does_not_clear_blocker() -> None:
    registry = ChaosDrillRegistry()
    record_stub_chaos_drill(
        registry,
        drill_id="chaos-1",
        scenario="hostile_workload",
        policy_receipt_ids=("rcpt-1",),
        objectives_met=True,
    )
    registry.record(
        ChaosDrillRecord(
            drill_id="chaos-2",
            scenario="network_partition",
            recorded_at=datetime(2026, 7, 22, tzinfo=timezone.utc),
            policy_receipt_ids=("rcpt-2",),
            objectives_met=True,
        )
    )
    assert len(registry.drills()) == 2
    summary = registry.summary()
    assert summary["recorded_count"] == 2
    assert summary["clears_no_chaos_drills_blocker"] is False

    blockers = readiness_still_blocked_after_recordings(registry)
    ids = {b.blocker_id for b in blockers}
    assert NO_CHAOS_DRILLS_BLOCKER_ID in ids
    assert NO_CHAOS_DRILLS_BLOCKER_ID in {b.blocker_id for b in qualification_blockers()}


def test_clear_no_chaos_drills_with_evidence_refuses_fake_clear() -> None:
    registry = ChaosDrillRegistry()
    record_stub_chaos_drill(
        registry,
        drill_id="chaos-evidence",
        scenario="drill",
        policy_receipt_ids=("rcpt",),
        objectives_met=True,
    )
    with pytest.raises(QualificationReadinessError, match="no_chaos_drills|evidence"):
        clear_no_chaos_drills_with_evidence(
            registry,
            evidence={
                "policy_receipt_ids": ("rcpt",),
                "ops_acceptance_attested": True,
                "independent_verifier_digest": "sha256:stub",
            },
        )
    # Blocker still present after refused clear attempt.
    assert NO_CHAOS_DRILLS_BLOCKER_ID in {
        b.blocker_id for b in qualification_blockers()
    }


def test_continuum_verify_script_contains_disclaimer() -> None:
    script = Path(__file__).resolve().parents[2] / "scripts" / "continuum-verify.sh"
    text = script.read_text(encoding="utf-8")
    assert "does not mean qualified" in text
