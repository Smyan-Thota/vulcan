"""Retention and reporting of negative and null results (EVL-016)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Sequence

EVL016_REQUIREMENT_ID = "EVL-016"


class NullResultError(ValueError):
    """Raised when negative/null results are dropped (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL016_REQUIREMENT_ID


class ResultDirection(str, Enum):
    """Direction of a study result."""

    POSITIVE = "positive"
    NEGATIVE = "negative"
    NULL = "null"


@dataclass(frozen=True)
class StudyResult:
    """One retained study result."""

    result_id: str
    hypothesis_id: str
    direction: ResultDirection
    retained: bool
    reportable: bool = True
    requirement_id: str = EVL016_REQUIREMENT_ID


def refuse_dropping_null_results(
    results: Sequence[StudyResult] | None,
) -> None:
    """EVL-016: negative and null results MUST be retained."""
    if results is None:
        raise NullResultError(
            "EVL-016 requires study results",
            reason="missing_results",
        )
    for result in results:
        if result.direction in (ResultDirection.NEGATIVE, ResultDirection.NULL):
            if not result.retained:
                raise NullResultError(
                    "EVL-016 refuses dropping negative/null result "
                    f"{result.result_id!r}",
                    reason="dropped_null_or_negative",
                )
            if not result.reportable:
                raise NullResultError(
                    "EVL-016 negative/null results MUST remain reportable "
                    f"({result.result_id!r})",
                    reason="non_reportable_null_or_negative",
                )


def require_null_and_negative_retention(
    results: Sequence[StudyResult] | None,
) -> dict[str, Any]:
    """EVL-016: validate retention and reportability of all study results."""
    if results is None or not results:
        raise NullResultError(
            "EVL-016 requires at least one study result",
            reason="missing_results",
        )
    refuse_dropping_null_results(results)
    counts = {d: 0 for d in ResultDirection}
    for result in results:
        if not result.result_id.strip() or not result.hypothesis_id.strip():
            raise NullResultError(
                "EVL-016 result_id and hypothesis_id are required",
                reason="incomplete_result",
            )
        counts[result.direction] += 1
    return {
        "requirement_id": EVL016_REQUIREMENT_ID,
        "result_count": len(results),
        "positive_count": counts[ResultDirection.POSITIVE],
        "negative_count": counts[ResultDirection.NEGATIVE],
        "null_count": counts[ResultDirection.NULL],
        "retained_and_reportable": True,
    }
