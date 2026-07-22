"""Result stratification by model, provider, adapter, and risk axes (EVL-018)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

EVL018_REQUIREMENT_ID = "EVL-018"


class StratificationError(ValueError):
    """Raised when results lack required stratification (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL018_REQUIREMENT_ID


class StratificationAxis(str, Enum):
    """EVL-018 axes for mandatory stratification where appropriate."""

    MODEL = "model"
    PROVIDER = "provider"
    ADAPTER = "adapter"
    TASK_FAMILY = "task_family"
    FAULT = "fault"
    RISK = "risk"
    SANDBOX = "sandbox"
    DOMAIN = "domain"


CORE_STRATIFICATION_AXES: frozenset[StratificationAxis] = frozenset(
    {
        StratificationAxis.MODEL,
        StratificationAxis.PROVIDER,
        StratificationAxis.ADAPTER,
        StratificationAxis.TASK_FAMILY,
        StratificationAxis.FAULT,
        StratificationAxis.RISK,
        StratificationAxis.SANDBOX,
    }
)


@dataclass(frozen=True)
class StratifiedSlice:
    """One stratified result slice."""

    axis: StratificationAxis
    stratum_value: str
    endpoint_id: str
    value: Any
    requirement_id: str = EVL018_REQUIREMENT_ID


def refuse_unstratified_aggregate(
    *,
    aggregate_only: bool,
    slices: Sequence[StratifiedSlice] | None,
) -> None:
    """EVL-018: fail closed when only unstratified aggregates are reported."""
    if aggregate_only and (slices is None or not slices):
        raise StratificationError(
            "EVL-018 refuses aggregate-only reporting without stratified slices",
            reason="unstratified_aggregate",
        )


def require_result_stratification(
    slices: Sequence[StratifiedSlice] | None,
    *,
    required_axes: Sequence[StratificationAxis] | None = None,
) -> dict[str, Any]:
    """EVL-018: results MUST be stratified by declared axes."""
    if slices is None or not slices:
        raise StratificationError(
            "EVL-018 requires stratified result slices",
            reason="missing_stratification",
        )
    needed = frozenset(required_axes) if required_axes else CORE_STRATIFICATION_AXES
    present_axes: set[StratificationAxis] = set()
    by_axis: dict[str, list[dict[str, Any]]] = {}
    for item in slices:
        if not item.stratum_value.strip() or not item.endpoint_id.strip():
            raise StratificationError(
                "EVL-018 stratum_value and endpoint_id are required",
                reason="incomplete_slice",
            )
        present_axes.add(item.axis)
        by_axis.setdefault(item.axis.value, []).append(
            {
                "stratum_value": item.stratum_value,
                "endpoint_id": item.endpoint_id,
                "value": item.value,
            }
        )
    missing = sorted(a.value for a in needed - present_axes)
    if missing:
        raise StratificationError(
            "EVL-018 missing required stratification axes: " + ", ".join(missing),
            reason="missing_axes",
        )
    return {
        "requirement_id": EVL018_REQUIREMENT_ID,
        "axes": by_axis,
        "stratified": True,
    }


def stratification_from_metadata(
    metadata: Mapping[str, Any] | None,
    *,
    endpoint_id: str,
    value: Any,
) -> list[StratifiedSlice]:
    """Build stratified slices from trial metadata keys matching EVL-018 axes."""
    if metadata is None:
        return []
    slices: list[StratifiedSlice] = []
    for axis in StratificationAxis:
        raw = metadata.get(axis.value)
        if raw is not None and str(raw).strip():
            slices.append(
                StratifiedSlice(
                    axis=axis,
                    stratum_value=str(raw),
                    endpoint_id=endpoint_id,
                    value=value,
                )
            )
    return slices
