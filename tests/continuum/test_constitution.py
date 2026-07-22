"""Constitution loader tests."""

from __future__ import annotations

from vulcan_continuum.constitution import load_constitution


def test_load_constitution_includes_claim_ladder_and_rules() -> None:
    constitution = load_constitution()
    summary = constitution.summary()
    assert constitution.version == "0.1.0"
    assert "conformance" in constitution.claim_ladder
    assert "CLM-003" in constitution.independence_rules
    assert "legacy_synthetic" in constitution.run_kinds
    assert "task_success" in constitution.outcome_kinds
    assert "denominator" in constitution.metric_required_fields
    assert summary["version"] == "0.1.0"
