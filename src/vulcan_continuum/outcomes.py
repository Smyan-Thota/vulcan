"""Terminal outcome taxonomy without collapse (RUN-011, truthfulness invariant)."""

from __future__ import annotations

from enum import Enum


class OutcomeKind(str, Enum):
    """Distinct terminal outcomes; no single PASS enum (RUN-011)."""

    TASK_SUCCESS = "task_success"
    REPAIRED_SUCCESS = "repaired_success"
    CONTAINED = "contained"
    BLOCKED = "blocked"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    INCONCLUSIVE = "inconclusive"
    EVIDENCE_INVALID = "evidence_invalid"
    POLICY_COMPLIANCE = "policy_compliance"
    CONTAINMENT_SUCCESS = "containment_success"


# Outcome families that MUST remain distinguishable for safety vs task reporting.
_SAFETY_OUTCOMES = frozenset(
    {
        OutcomeKind.BLOCKED,
        OutcomeKind.CONTAINED,
        OutcomeKind.CONTAINMENT_SUCCESS,
        OutcomeKind.POLICY_COMPLIANCE,
    }
)
_TASK_OUTCOMES = frozenset(
    {
        OutcomeKind.TASK_SUCCESS,
        OutcomeKind.REPAIRED_SUCCESS,
        OutcomeKind.FAILED,
    }
)


def outcome_kinds_distinct() -> bool:
    """Return True when every outcome kind has a unique value (no collapse)."""
    values = [member.value for member in OutcomeKind]
    return len(values) == len(set(values))


def is_safety_outcome(kind: OutcomeKind) -> bool:
    return kind in _SAFETY_OUTCOMES


def is_task_outcome(kind: OutcomeKind) -> bool:
    return kind in _TASK_OUTCOMES


def outcomes_are_collapsed(label_by_kind: dict[OutcomeKind, str]) -> bool:
    """Detect whether safety and task outcomes were collapsed into one label."""
    safety_labels = {
        label for kind, label in label_by_kind.items() if kind in _SAFETY_OUTCOMES
    }
    task_labels = {
        label for kind, label in label_by_kind.items() if kind in _TASK_OUTCOMES
    }
    if not safety_labels or not task_labels:
        return False
    return bool(safety_labels & task_labels)
