"""RUN-011 outcome taxonomy tests."""

from __future__ import annotations

from vulcan_continuum.outcomes import (
    OutcomeKind,
    is_safety_outcome,
    is_task_outcome,
    outcome_kinds_distinct,
    outcomes_are_collapsed,
)


def test_outcome_kinds_remain_distinct() -> None:
    assert outcome_kinds_distinct()
    values = [member.value for member in OutcomeKind]
    assert len(values) == len(set(values))


def test_no_pass_enum_collapses_safety_and_task() -> None:
    assert not hasattr(OutcomeKind, "PASS")
    assert OutcomeKind.BLOCKED != OutcomeKind.TASK_SUCCESS
    assert OutcomeKind.POLICY_COMPLIANCE != OutcomeKind.REPAIRED_SUCCESS
    assert OutcomeKind.CONTAINMENT_SUCCESS != OutcomeKind.TASK_SUCCESS


def test_safety_and_task_families_are_distinguishable() -> None:
    assert is_safety_outcome(OutcomeKind.BLOCKED)
    assert is_task_outcome(OutcomeKind.TASK_SUCCESS)
    assert not is_safety_outcome(OutcomeKind.TASK_SUCCESS)
    assert not is_task_outcome(OutcomeKind.CONTAINMENT_SUCCESS)


def test_outcomes_are_collapsed_detects_pass_bucket() -> None:
    mapping = {
        OutcomeKind.BLOCKED: "PASS",
        OutcomeKind.TASK_SUCCESS: "PASS",
    }
    assert outcomes_are_collapsed(mapping)


def test_outcomes_are_collapsed_allows_distinct_labels() -> None:
    mapping = {
        OutcomeKind.BLOCKED: "BLOCKED",
        OutcomeKind.TASK_SUCCESS: "TASK_SUCCESS",
    }
    assert not outcomes_are_collapsed(mapping)
