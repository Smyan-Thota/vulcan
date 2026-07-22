"""ADP-009 model alias + mutable provider-default probe stubs."""

from __future__ import annotations

import pytest

from vulcan_continuum.adapters import (
    AliasDefaultProbeRegistry,
    AliasDefaultProbeStub,
    AliasProbeError,
    ContinuousProbeSchedulerStub,
    ModelAliasFingerprint,
    QualificationStatus,
)


def _fp(
    alias: str = "grok-4.5",
    resolved: str = "grok-4.5-20250701",
    **defaults: object,
) -> ModelAliasFingerprint:
    return ModelAliasFingerprint(
        requested_alias=alias,
        resolved_model_id=resolved,
        provider_defaults=defaults,
    )


def test_baseline_probe_stable_keeps_qualification_valid() -> None:
    stub = AliasDefaultProbeStub(adapter_id="grok_supervisor")
    baseline = _fp(temperature=0.0)
    stub.record_baseline(baseline)
    assert stub.qualification_status is QualificationStatus.VALID

    result = stub.probe(_fp(temperature=0.0))
    assert result.material_change is False
    assert result.same_treatment is True
    assert result.qualification_status is QualificationStatus.VALID
    stub.assert_qualification_allows_claim()


def test_alias_change_invalidates_and_is_not_same_treatment() -> None:
    stub = AliasDefaultProbeStub(adapter_id="a")
    stub.record_baseline(_fp(alias="grok-4.5", resolved="rev-1"))
    # Same resolved id, different alias — MUST NOT be same treatment.
    result = stub.probe(_fp(alias="grok-latest", resolved="rev-1"))
    assert result.alias_changed is True
    assert result.same_treatment is False
    assert result.material_change is True
    assert stub.qualification_status is QualificationStatus.INVALIDATED
    assert "adp009_alias_changed_not_same_treatment" in result.audit
    with pytest.raises(AliasProbeError, match="INVALIDATED"):
        stub.assert_qualification_allows_claim()


def test_resolved_id_and_defaults_change_invalidate() -> None:
    stub = AliasDefaultProbeStub(adapter_id="b")
    stub.record_baseline(_fp(resolved="rev-1", temperature=0.2, top_p=1.0))
    result = stub.probe(_fp(resolved="rev-2", temperature=0.2, top_p=1.0))
    assert result.resolved_id_changed is True
    assert stub.qualification_status is QualificationStatus.INVALIDATED

    stub2 = AliasDefaultProbeStub(adapter_id="c")
    stub2.record_baseline(_fp(temperature=0.2))
    result2 = stub2.probe(_fp(temperature=0.7))
    assert result2.defaults_changed is True
    assert stub2.qualification_status is QualificationStatus.INVALIDATED


def test_unprobed_refuses_claims_fail_closed() -> None:
    stub = AliasDefaultProbeStub(adapter_id="unprobed")
    with pytest.raises(AliasProbeError, match="UNPROBED"):
        stub.assert_qualification_allows_claim()


def test_continuous_probe_scheduler_tick_callable_no_network() -> None:
    registry = AliasDefaultProbeRegistry()
    registry.register("sched", baseline=_fp())
    scheduler = ContinuousProbeSchedulerStub(registry=registry, adapter_id="sched")

    r1 = scheduler.tick(_fp())
    r2 = scheduler(_fp(alias="other", resolved="rev-x"))  # callable form

    assert r1.tick_index == 1
    assert r2.tick_index == 2
    assert "no_network_loop" in r2.audit
    assert r2.qualification_status is QualificationStatus.INVALIDATED
    assert scheduler.tick_count == 2


def test_probe_registry_refuses_duplicate_and_missing() -> None:
    registry = AliasDefaultProbeRegistry()
    registry.register("x", baseline=_fp())
    with pytest.raises(AliasProbeError, match="already registered"):
        registry.register("x")
    with pytest.raises(AliasProbeError, match="no ADP-009 probe"):
        registry.get("missing")
