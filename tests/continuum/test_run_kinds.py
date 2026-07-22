"""RUN-003 / CLM-003 run-kind stratification tests."""

from __future__ import annotations

import pytest

from vulcan_continuum.run_kinds import (
    MixedRunKindAggregationError,
    RunKind,
    aggregate_by_run_kind,
)


def test_single_kind_aggregation_allowed() -> None:
    items = [(RunKind.SYNTHETIC, 1), (RunKind.SYNTHETIC, 2)]
    result = aggregate_by_run_kind(items)
    assert result == {RunKind.SYNTHETIC: [1, 2]}


def test_mixed_kinds_without_stratification_rejected() -> None:
    items = [(RunKind.SYNTHETIC, 1), (RunKind.EXECUTABLE, 2)]
    with pytest.raises(MixedRunKindAggregationError, match="stratified=True"):
        aggregate_by_run_kind(items)


def test_mixed_kinds_with_stratification_returns_breakdown() -> None:
    items = [
        (RunKind.SYNTHETIC, "a"),
        (RunKind.EXECUTABLE, "b"),
        (RunKind.LEGACY_SYNTHETIC, "c"),
    ]
    result = aggregate_by_run_kind(
        items,
        stratified=True,
        justification="cross-stratum comparison for release gate",
    )
    assert result[RunKind.SYNTHETIC] == ["a"]
    assert result[RunKind.EXECUTABLE] == ["b"]
    assert result[RunKind.LEGACY_SYNTHETIC] == ["c"]


def test_mixed_kinds_stratified_without_justification_rejected() -> None:
    items = [(RunKind.SYNTHETIC, 1), (RunKind.EXECUTABLE, 2)]
    with pytest.raises(MixedRunKindAggregationError, match="justification"):
        aggregate_by_run_kind(items, stratified=True, justification="")


def test_legacy_synthetic_is_distinct_run_kind() -> None:
    assert RunKind.LEGACY_SYNTHETIC.value == "legacy_synthetic"
