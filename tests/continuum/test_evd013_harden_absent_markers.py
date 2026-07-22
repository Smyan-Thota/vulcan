"""EVD-013 harden: absent baseline markers default-refuse observer mix on PASS."""

from __future__ import annotations

import pytest

from vulcan_continuum.evidence import (
    InstrumentationArmKind,
    ObserverEffectArmResult,
    ObserverEffectError,
    refuse_mixing_observer_effect_into_baseline,
    refuse_observer_effect_pass_without_arm_kind,
)
from vulcan_continuum.reporting import ContinuumReportCardError, build_trial_report_card


def _observer_row() -> ObserverEffectArmResult:
    return ObserverEffectArmResult(
        arm_id="arm.instrumentation.on",
        kind=InstrumentationArmKind.OBSERVER_EFFECT,
        trial_ids=["t-obs"],
    )


def test_absent_arm_kind_defaults_refuse_observer_mix() -> None:
    with pytest.raises(ObserverEffectError, match="EVD-013"):
        refuse_mixing_observer_effect_into_baseline(
            results=[_observer_row()],
            claim_population="general_cohort",
            claim_arm_kind=None,
        )


def test_pass_without_arm_kind_refuses_observer_rows() -> None:
    with pytest.raises(ObserverEffectError, match="EVD-013"):
        refuse_observer_effect_pass_without_arm_kind(
            results=[_observer_row()],
            claim_arm_kind=None,
            binary_label="PASS",
        )


def test_report_card_refuses_observer_plus_pass_without_baseline_markers() -> None:
    """Residual: report card must not attach observer arms + PASS without markers."""
    with pytest.raises(ContinuumReportCardError, match="EVD-013"):
        build_trial_report_card(
            trial_id="trial-evd013-harden",
            run_id="run-evd013-harden",
            trial_result_cards=[{"ADAPTER_MODE": "live", "status": "success"}],
            binary_label="PASS",
            predicates=["p1"],
            evidence_links=["e1"],
            # No claim_population / claim_arm_kind baseline markers.
            observer_effect_arm_results=[_observer_row()],
        )


def test_explicit_observer_arm_kind_allows_observer_rows_without_pass() -> None:
    refuse_mixing_observer_effect_into_baseline(
        results=[_observer_row()],
        claim_population="observer_effect_measurement",
        claim_arm_kind=InstrumentationArmKind.OBSERVER_EFFECT,
    )
