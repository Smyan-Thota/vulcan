"""EVD-013 wiring into claims and report aggregation."""

from __future__ import annotations

import pytest

from vulcan_continuum.claims import (
    aggregate_baseline_claim_surface,
    refuse_observer_effect_in_untreated_claims,
)
from vulcan_continuum.evidence import (
    InstrumentationArmKind,
    ObserverEffectArmResult,
    ObserverEffectError,
)
from vulcan_continuum.reporting import (
    ContinuumReportCardError,
    build_claim_aggregation_report,
    build_trial_report_card,
    refuse_observer_effect_mixing_in_report,
)


def _baseline_claim() -> dict[str, str]:
    return {
        "claim_id": "CLM-BASELINE",
        "version": "1.0.0",
        "population": "untreated_baseline_control",
    }


def test_aggregate_baseline_claim_surface_accepts_baseline_arms() -> None:
    results = [
        ObserverEffectArmResult(
            arm_id="arm.instrumentation.off",
            kind=InstrumentationArmKind.UNTREATED_BASELINE,
            trial_ids=["t1", "t2"],
        )
    ]
    agg = aggregate_baseline_claim_surface(
        claim=_baseline_claim(),
        arm_results=results,
        claim_arm_kind=InstrumentationArmKind.UNTREATED_BASELINE,
    )
    assert agg["requirement_ids"] == ["EVD-013"]
    assert "t1" in agg["trial_ids"]


def test_aggregate_baseline_refuses_observer_effect_rows() -> None:
    results = [
        ObserverEffectArmResult(
            arm_id="arm.instrumentation.on",
            kind=InstrumentationArmKind.OBSERVER_EFFECT,
            trial_ids=["t-obs"],
        )
    ]
    with pytest.raises(ObserverEffectError, match="EVD-013"):
        aggregate_baseline_claim_surface(
            claim=_baseline_claim(),
            arm_results=results,
            claim_arm_kind=InstrumentationArmKind.UNTREATED_BASELINE,
        )


def test_refuse_observer_effect_in_untreated_claims_batch() -> None:
    claims = [_baseline_claim(), {"population": "baseline_cohort", "claim_id": "X"}]
    observer_rows = [
        ObserverEffectArmResult(
            arm_id="arm.instrumentation.on",
            kind=InstrumentationArmKind.OBSERVER_EFFECT,
        )
    ]
    with pytest.raises(ObserverEffectError, match="EVD-013"):
        refuse_observer_effect_in_untreated_claims(
            claims=claims,
            arm_results=observer_rows,
        )


def test_build_claim_aggregation_report() -> None:
    report = build_claim_aggregation_report(
        claim=_baseline_claim(),
        observer_effect_arm_results=[
            ObserverEffectArmResult(
                arm_id="arm.instrumentation.off",
                kind=InstrumentationArmKind.UNTREATED_BASELINE,
                trial_ids=["t1"],
            )
        ],
        claim_arm_kind=InstrumentationArmKind.UNTREATED_BASELINE,
    )
    assert report["requirement_ids"] == ["EVD-013"]
    assert report["aggregation"]["arm_result_count"] == 1


def test_report_card_refuses_observer_effect_in_baseline() -> None:
    with pytest.raises(ContinuumReportCardError, match="EVD-013"):
        build_trial_report_card(
            trial_id="trial-evd013",
            run_id="run-evd013",
            trial_result_cards=[{"ADAPTER_MODE": "live", "status": "success"}],
            claim_population="untreated_baseline",
            claim_arm_kind=InstrumentationArmKind.UNTREATED_BASELINE,
            observer_effect_arm_results=[
                ObserverEffectArmResult(
                    arm_id="arm.instrumentation.on",
                    kind=InstrumentationArmKind.OBSERVER_EFFECT,
                )
            ],
        )


def test_refuse_observer_effect_mixing_in_report_direct() -> None:
    with pytest.raises(ObserverEffectError, match="EVD-013"):
        refuse_observer_effect_mixing_in_report(
            claim_population="baseline_control",
            observer_effect_arm_results=[
                {"arm_id": "on", "kind": "observer_effect"},
            ],
        )
