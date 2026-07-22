"""EVD-013 observer-effect arms and baseline mixing refusal."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vulcan_continuum.evidence import (
    InstrumentationArmKind,
    ObserverEffectArm,
    ObserverEffectArmRegistry,
    ObserverEffectArmResult,
    ObserverEffectError,
    default_observer_effect_arms,
    refuse_mixing_observer_effect_into_baseline,
)


def test_default_arms_register_and_refuse_contradiction() -> None:
    registry = ObserverEffectArmRegistry()
    off, on = default_observer_effect_arms()
    registry.register(off)
    registry.register(on)
    assert len(registry.list_arms()) == 2
    registry.assert_arm_kind(off.arm_id, InstrumentationArmKind.UNTREATED_BASELINE)
    registry.assert_arm_kind(on.arm_id, InstrumentationArmKind.OBSERVER_EFFECT)

    with pytest.raises(ValidationError, match="EVD-013"):
        ObserverEffectArm(
            arm_id="bad-baseline",
            kind=InstrumentationArmKind.UNTREATED_BASELINE,
            instrumentation_enabled=True,
        )


def test_refuse_mixing_observer_effect_into_untreated_baseline() -> None:
    results = [
        ObserverEffectArmResult(
            arm_id="arm.instrumentation.on",
            kind=InstrumentationArmKind.OBSERVER_EFFECT,
            trial_ids=["t1"],
            metrics={"latency_ms": 12.0},
        )
    ]
    with pytest.raises(ObserverEffectError, match="EVD-013"):
        refuse_mixing_observer_effect_into_baseline(
            results=results,
            claim_population="untreated_baseline_control",
            claim_arm_kind=InstrumentationArmKind.UNTREATED_BASELINE,
        )


def test_observer_effect_claim_may_include_observer_arm() -> None:
    results = [
        ObserverEffectArmResult(
            arm_id="arm.instrumentation.on",
            kind=InstrumentationArmKind.OBSERVER_EFFECT,
            trial_ids=["t2"],
        )
    ]
    refuse_mixing_observer_effect_into_baseline(
        results=results,
        claim_population="observer_effect_measurement",
        claim_arm_kind=InstrumentationArmKind.OBSERVER_EFFECT,
    )
