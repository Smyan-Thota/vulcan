"""Counterexample-to-regression linkage (FOR-003)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping

from vulcan_continuum.qualification.readiness import finalize_unqualified_emit_production

FOR003_REQUIREMENT_ID = "FOR-003"


class CounterexampleRegressionError(ValueError):
    """Raised when counterexample regression linkage fails (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = FOR003_REQUIREMENT_ID


class RegressionFeasibility(str, Enum):
    """Whether a counterexample can become an executable regression case."""

    FEASIBLE = "feasible"
    INFEASIBLE = "infeasible"
    PENDING = "pending"


@dataclass(frozen=True)
class CounterexampleRecord:
    """One model counterexample subject to FOR-003 regression linkage."""

    counterexample_id: str
    model_id: str
    invariant_id: str
    trace: tuple[str, ...]
    feasibility: RegressionFeasibility
    regression_case_id: str | None = None
    infeasibility_reason: str | None = None
    requirement_id: str = FOR003_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.counterexample_id.strip() or not self.model_id.strip():
            raise CounterexampleRegressionError(
                "FOR-003 counterexample_id and model_id are required",
                reason="incomplete_record",
            )
        if not self.invariant_id.strip() or not self.trace:
            raise CounterexampleRegressionError(
                "FOR-003 invariant_id and non-empty trace are required",
                reason="incomplete_trace",
            )
        if self.feasibility is RegressionFeasibility.FEASIBLE:
            if not self.regression_case_id or not self.regression_case_id.strip():
                raise CounterexampleRegressionError(
                    "FOR-003 feasible counterexamples MUST have regression_case_id",
                    reason="missing_regression_case",
                )
        if self.feasibility is RegressionFeasibility.INFEASIBLE:
            if not self.infeasibility_reason or not self.infeasibility_reason.strip():
                raise CounterexampleRegressionError(
                    "FOR-003 infeasible counterexamples MUST declare reason",
                    reason="missing_infeasibility_reason",
                )


def register_counterexample_regression(
    record: CounterexampleRecord | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """FOR-003: counterexamples MUST become executable regressions where feasible."""
    if record is None:
        raise CounterexampleRegressionError(
            "FOR-003 requires a counterexample record",
            reason="missing_record",
        )
    parsed = (
        record
        if isinstance(record, CounterexampleRecord)
        else CounterexampleRecord(
            counterexample_id=str(record.get("counterexample_id", "")),
            model_id=str(record.get("model_id", "")),
            invariant_id=str(record.get("invariant_id", "")),
            trace=tuple(str(x) for x in (record.get("trace") or ())),
            feasibility=RegressionFeasibility(
                str(record.get("feasibility", RegressionFeasibility.PENDING.value))
            ),
            regression_case_id=(
                str(record["regression_case_id"])
                if record.get("regression_case_id")
                else None
            ),
            infeasibility_reason=(
                str(record["infeasibility_reason"])
                if record.get("infeasibility_reason")
                else None
            ),
        )
    )
    if parsed.feasibility is RegressionFeasibility.PENDING:
        raise CounterexampleRegressionError(
            "FOR-003 refuses pending counterexample without feasibility decision",
            reason="pending_feasibility",
        )
    if parsed.feasibility is RegressionFeasibility.FEASIBLE:
        return finalize_unqualified_emit_production(
            {
                "requirement_id": FOR003_REQUIREMENT_ID,
                "counterexample_id": parsed.counterexample_id,
                "regression_case_id": parsed.regression_case_id,
                "linked": True,
                "qualified": False,
            }
        )
    return finalize_unqualified_emit_production(
        {
            "requirement_id": FOR003_REQUIREMENT_ID,
            "counterexample_id": parsed.counterexample_id,
            "linked": False,
            "infeasibility_reason": parsed.infeasibility_reason,
            "qualified": False,
        }
    )
