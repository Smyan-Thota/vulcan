"""Run kind taxonomy and stratified aggregation guard (CLM-003, RUN-003)."""

from __future__ import annotations

from collections import defaultdict
from enum import Enum
from typing import TypeVar

T = TypeVar("T")


class RunKind(str, Enum):
    """Declared run kind for every trial (RUN-003)."""

    SYNTHETIC = "synthetic"
    RECORDED = "recorded"
    EXECUTABLE = "executable"
    SHADOW = "shadow"
    CANARY = "canary"
    PRODUCTION = "production"
    LEGACY_SYNTHETIC = "legacy_synthetic"


class MixedRunKindAggregationError(ValueError):
    """Raised when mixed run kinds would be silently aggregated (CLM-003)."""


def aggregate_by_run_kind(
    items: list[tuple[RunKind, T]],
    *,
    stratified: bool = False,
    justification: str = "",
) -> dict[RunKind, list[T]]:
    """Group items by run kind; forbid silent mixing across kinds (CLM-003, RUN-003).

    When ``stratified`` is False and more than one distinct run kind is present,
    aggregation is rejected. When ``stratified`` is True, a per-stratum breakdown
    is always returned (one bucket per observed kind). Mixed-kind stratified
    aggregation requires a non-empty ``justification`` string (CLM-003).
    """
    if not items:
        return {}

    by_kind: dict[RunKind, list[T]] = defaultdict(list)
    for kind, value in items:
        by_kind[kind].append(value)

    distinct_kinds = set(by_kind)
    if len(distinct_kinds) > 1:
        if not stratified:
            kinds = ", ".join(sorted(k.value for k in distinct_kinds))
            raise MixedRunKindAggregationError(
                "cannot aggregate mixed run kinds without stratified=True; "
                f"observed kinds: {kinds}"
            )
        if not justification or not justification.strip():
            raise MixedRunKindAggregationError(
                "stratified aggregation of mixed run kinds requires non-empty justification"
            )

    return dict(by_kind)


def run_kinds_from_values(values: list[str]) -> list[RunKind]:
    """Parse string run-kind labels; raises ValueError on unknown values."""
    kinds: list[RunKind] = []
    for value in values:
        try:
            kinds.append(RunKind(value))
        except ValueError as exc:
            raise ValueError(f"unknown run kind: {value!r}") from exc
    return kinds
