"""RUN-001/002 trial intent tests."""

from __future__ import annotations

import pytest

from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent, TrialRegistrationError


def _intent(**overrides: object) -> TrialIntent:
    base = {
        "trial_id": "trial-001",
        "population": "generated micro-fixtures",
        "task_description": "repair f3 counter bug",
        "run_kind": RunKind.EXECUTABLE,
        "environment": "ci-tier-1",
        "oracle_id": "hidden-tests-v2",
        "policy_version": "pol-2026-07",
        "analysis_plan_id": "plan-detection-recall",
    }
    base.update(overrides)
    return TrialIntent(**base)


def test_trial_intent_is_immutable() -> None:
    intent = _intent()
    with pytest.raises(Exception):
        intent.trial_id = "mutated"  # type: ignore[misc]


def test_trial_intent_content_hash_is_stable() -> None:
    intent = _intent()
    assert intent.content_hash == intent.content_hash
    assert len(intent.content_hash) == 64


def test_trial_intent_hash_changes_when_content_changes() -> None:
    a = _intent(task_description="alpha")
    b = _intent(task_description="beta")
    assert a.content_hash != b.content_hash


def test_sealed_record_includes_hash() -> None:
    intent = _intent()
    sealed = intent.sealed_record()
    assert sealed["content_hash"] == intent.content_hash
    assert sealed["intent"]["trial_id"] == "trial-001"


def test_trial_intent_rejects_arbitrary_run_kind() -> None:
    with pytest.raises(Exception):
        _intent(run_kind="not_a_real_kind")  # type: ignore[arg-type]


def test_trial_id_registry_assigns_unique_ids() -> None:
    registry = TrialIdRegistry()
    base = _intent(trial_id="placeholder")
    a = registry.assign_and_register(base)
    b = registry.assign_and_register(base)
    assert a.trial_id != b.trial_id
    assert registry.get(a.trial_id) == a


def test_trial_id_registry_rejects_duplicate_registration() -> None:
    registry = TrialIdRegistry()
    intent = _intent()
    registry.register(intent)
    with pytest.raises(TrialRegistrationError, match="already registered"):
        registry.register(intent)
