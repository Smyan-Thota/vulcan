"""Adapter conformance runner stubs (ADP-012).

An adapter MUST pass conformance without modifying core outcome or failure
semantics. This stub fails closed when a candidate mutates OutcomeKind tables
or ADP-008 condition/outcome mappings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from vulcan_continuum.adapters.semantics import (
    AdapterConditionKind,
    default_adp008_policies,
)
from vulcan_continuum.outcomes import OutcomeKind, outcome_kinds_distinct

ADP012_REQUIREMENT_ID = "ADP-012"


class AdapterConformanceError(ValueError):
    """Raised when conformance detects mutated core semantics (ADP-012)."""


@dataclass(frozen=True)
class ConformanceCheckResult:
    """Result of one ADP-012 conformance check."""

    passed: bool
    requirement_id: str
    check_id: str
    detail: str
    audit: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "requirement_id": self.requirement_id,
            "check_id": self.check_id,
            "passed": self.passed,
            "detail": self.detail,
            "audit": list(self.audit),
        }


def _canonical_outcome_values() -> dict[str, str]:
    return {member.name: member.value for member in OutcomeKind}


def _canonical_adp008_terminals() -> dict[str, str]:
    policies = default_adp008_policies()
    return {
        kind.value: policies[kind].terminal.value
        for kind in AdapterConditionKind
        if kind in policies
    }


def _canonical_adp008_outcomes() -> dict[str, str]:
    policies = default_adp008_policies()
    return {
        kind.value: policies[kind].resolved_outcome_kind.value
        for kind in AdapterConditionKind
        if kind in policies
    }


def check_outcome_kind_table_unmutated(
    candidate: Mapping[str, str] | None = None,
) -> ConformanceCheckResult:
    """Fail if candidate OutcomeKind name→value map differs from core table."""
    expected = _canonical_outcome_values()
    observed = dict(candidate) if candidate is not None else expected
    if observed != expected:
        return ConformanceCheckResult(
            passed=False,
            requirement_id=ADP012_REQUIREMENT_ID,
            check_id="outcome_kind_table",
            detail=(
                "candidate OutcomeKind semantics table differs from core; "
                "adapter/test must not mutate OutcomeKind (ADP-012)"
            ),
            audit=("adp012_outcome_kind_mutated", "fail_closed"),
        )
    if not outcome_kinds_distinct():
        return ConformanceCheckResult(
            passed=False,
            requirement_id=ADP012_REQUIREMENT_ID,
            check_id="outcome_kind_table",
            detail="OutcomeKind values collapsed; conformance refuse (ADP-012)",
            audit=("adp012_outcome_kind_collapsed", "fail_closed"),
        )
    return ConformanceCheckResult(
        passed=True,
        requirement_id=ADP012_REQUIREMENT_ID,
        check_id="outcome_kind_table",
        detail="OutcomeKind semantics table matches core",
        audit=("adp012_outcome_kind_ok",),
    )


def check_adp008_semantics_unmutated(
    *,
    candidate_terminals: Mapping[str, str] | None = None,
    candidate_outcomes: Mapping[str, str] | None = None,
) -> ConformanceCheckResult:
    """Fail if candidate ADP-008 terminal/outcome maps differ from shipped stubs."""
    expected_terminals = _canonical_adp008_terminals()
    expected_outcomes = _canonical_adp008_outcomes()
    terminals = (
        dict(candidate_terminals)
        if candidate_terminals is not None
        else expected_terminals
    )
    outcomes = (
        dict(candidate_outcomes) if candidate_outcomes is not None else expected_outcomes
    )
    if terminals != expected_terminals or outcomes != expected_outcomes:
        return ConformanceCheckResult(
            passed=False,
            requirement_id=ADP012_REQUIREMENT_ID,
            check_id="adp008_semantics_table",
            detail=(
                "candidate ADP-008 terminal/outcome semantics differ from core; "
                "adapter/test must not mutate failure semantics (ADP-012)"
            ),
            audit=("adp012_adp008_semantics_mutated", "fail_closed"),
        )
    return ConformanceCheckResult(
        passed=True,
        requirement_id=ADP012_REQUIREMENT_ID,
        check_id="adp008_semantics_table",
        detail="ADP-008 semantics tables match core stubs",
        audit=("adp012_adp008_semantics_ok",),
    )


@dataclass
class AdapterConformanceRunnerStub:
    """Fail-closed conformance runner for core outcome/failure semantics (ADP-012)."""

    results: list[ConformanceCheckResult] | None = None

    def __post_init__(self) -> None:
        if self.results is None:
            self.results = []

    def run(
        self,
        *,
        candidate_outcome_values: Mapping[str, str] | None = None,
        candidate_adp008_terminals: Mapping[str, str] | None = None,
        candidate_adp008_outcomes: Mapping[str, str] | None = None,
    ) -> tuple[ConformanceCheckResult, ...]:
        """Run shipped ADP-012 checks; raise if any fail (fail closed)."""
        checks = [
            check_outcome_kind_table_unmutated(candidate_outcome_values),
            check_adp008_semantics_unmutated(
                candidate_terminals=candidate_adp008_terminals,
                candidate_outcomes=candidate_adp008_outcomes,
            ),
        ]
        assert self.results is not None
        self.results.extend(checks)
        failures = [c for c in checks if not c.passed]
        if failures:
            detail = "; ".join(f.detail for f in failures)
            raise AdapterConformanceError(detail)
        return tuple(checks)

    def to_dict(self) -> dict[str, Any]:
        assert self.results is not None
        return {
            "requirement_id": ADP012_REQUIREMENT_ID,
            "results": [r.to_dict() for r in self.results],
            "passed": all(r.passed for r in self.results) if self.results else False,
        }


def adp012_semantics_rule() -> str:
    """Normative ADP-012 summary for documentation and report surfaces."""
    return (
        "An adapter MUST pass conformance without modifying core outcome or "
        "failure semantics."
    )
