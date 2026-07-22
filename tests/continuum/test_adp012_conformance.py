"""ADP-012 conformance runner stub — refuse mutated core semantics."""

from __future__ import annotations

import pytest

from vulcan_continuum.adapters import (
    AdapterConformanceError,
    AdapterConformanceRunnerStub,
    check_outcome_kind_table_unmutated,
)
from vulcan_continuum.outcomes import OutcomeKind


def test_conformance_passes_when_core_tables_untouched() -> None:
    runner = AdapterConformanceRunnerStub()
    results = runner.run()
    assert all(r.passed for r in results)
    assert runner.to_dict()["passed"] is True
    assert runner.to_dict()["requirement_id"] == "ADP-012"


def test_conformance_fails_when_outcome_kind_mutated() -> None:
    mutated = {m.name: m.value for m in OutcomeKind}
    mutated["FAILED"] = "task_success"  # collapse failure into success
    check = check_outcome_kind_table_unmutated(mutated)
    assert check.passed is False
    assert "adp012_outcome_kind_mutated" in check.audit

    runner = AdapterConformanceRunnerStub()
    with pytest.raises(AdapterConformanceError, match="OutcomeKind"):
        runner.run(candidate_outcome_values=mutated)


def test_conformance_fails_when_adp008_terminals_mutated() -> None:
    runner = AdapterConformanceRunnerStub()
    with pytest.raises(AdapterConformanceError, match="ADP-008"):
        runner.run(
            candidate_adp008_terminals={"rate_limited": "failed"},  # shipped: inconclusive
        )
