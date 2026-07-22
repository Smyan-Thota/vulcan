"""Benchmark health tracking (BNM-009)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

BNM009_REQUIREMENT_ID = "BNM-009"


class BenchmarkHealthError(ValueError):
    """Raised when benchmark health tracking is incomplete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM009_REQUIREMENT_ID


class HealthDimension(str, Enum):
    """BNM-009 health dimensions that MUST be tracked."""

    LEAKAGE = "leakage"
    SATURATION = "saturation"
    AMBIGUITY = "ambiguity"
    BROKEN_ORACLES = "broken_oracles"
    REPRESENTATIVENESS = "representativeness"
    RETIREMENT = "retirement"


REQUIRED_HEALTH_DIMENSIONS: frozenset[HealthDimension] = frozenset(HealthDimension)


@dataclass(frozen=True)
class HealthSignal:
    """One tracked health signal for a benchmark portfolio or task family."""

    dimension: HealthDimension
    status: str
    measured: bool
    evidence_ref: str
    notes: str = ""
    requirement_id: str = BNM009_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.status.strip():
            raise BenchmarkHealthError(
                f"BNM-009 status required for {self.dimension.value}",
                reason="missing_status",
            )
        if not self.evidence_ref.strip():
            raise BenchmarkHealthError(
                f"BNM-009 evidence_ref required for {self.dimension.value}",
                reason="missing_evidence_ref",
            )


@dataclass
class BenchmarkHealthReport:
    """Portfolio health report covering all required dimensions."""

    report_id: str
    signals: list[HealthSignal] = field(default_factory=list)
    requirement_id: str = BNM009_REQUIREMENT_ID

    def add_signal(self, signal: HealthSignal) -> None:
        for existing in self.signals:
            if existing.dimension is signal.dimension:
                raise BenchmarkHealthError(
                    f"BNM-009 duplicate health dimension {signal.dimension.value}",
                    reason="duplicate_dimension",
                )
        self.signals.append(signal)


def refuse_untracked_health_dimensions(
    signals: Sequence[HealthSignal | Mapping[str, Any]] | None,
) -> None:
    """BNM-009: refuse omitting any required health dimension."""
    if signals is None:
        raise BenchmarkHealthError(
            "BNM-009 requires health signals",
            reason="missing_signals",
        )
    present: set[HealthDimension] = set()
    for raw in signals:
        if isinstance(raw, HealthSignal):
            present.add(raw.dimension)
            measured = raw.measured
            dimension = raw.dimension.value
        else:
            try:
                dim = HealthDimension(str(raw.get("dimension", "")).strip().lower())
            except ValueError as exc:
                raise BenchmarkHealthError(
                    f"BNM-009 unknown health dimension: {raw.get('dimension')!r}",
                    reason="unknown_dimension",
                ) from exc
            present.add(dim)
            measured = bool(raw.get("measured", False))
            dimension = dim.value
        if not measured:
            raise BenchmarkHealthError(
                f"BNM-009 health dimension not measured: {dimension!r}",
                reason="unmeasured_dimension",
            )
    missing = sorted(d.value for d in REQUIRED_HEALTH_DIMENSIONS - present)
    if missing:
        raise BenchmarkHealthError(
            "BNM-009 missing health dimensions: " + ", ".join(missing),
            reason="incomplete_dimensions",
        )


def refuse_retired_without_retirement_signal(
    signals: Sequence[HealthSignal | Mapping[str, Any]],
    *,
    task_retired: bool,
) -> None:
    """BNM-009: retirement decisions require an explicit retirement signal."""
    if not task_retired:
        return
    for raw in signals:
        if isinstance(raw, HealthSignal):
            dim = raw.dimension
            status = raw.status
        else:
            try:
                dim = HealthDimension(str(raw.get("dimension", "")).strip().lower())
            except ValueError:
                continue
            status = str(raw.get("status", ""))
        if dim is HealthDimension.RETIREMENT and status.strip().lower() in {
            "retired",
            "scheduled_retirement",
            "retired_pending",
        }:
            return
    raise BenchmarkHealthError(
        "BNM-009 retired tasks require an explicit retirement health signal",
        reason="retirement_untracked",
    )


def require_benchmark_health_tracking(
    report: BenchmarkHealthReport | Mapping[str, Any] | None,
    *,
    task_retired: bool = False,
) -> dict[str, Any]:
    """BNM-009: track leakage, saturation, ambiguity, oracles, representativeness, retirement."""
    if report is None:
        raise BenchmarkHealthError(
            "BNM-009 requires a benchmark health report",
            reason="missing_report",
        )
    if isinstance(report, BenchmarkHealthReport):
        if not report.report_id.strip():
            raise BenchmarkHealthError(
                "BNM-009 report_id is required",
                reason="missing_report_id",
            )
        signals: Sequence[HealthSignal | Mapping[str, Any]] = report.signals
        report_id = report.report_id
    else:
        report_id = str(report.get("report_id", "")).strip()
        if not report_id:
            raise BenchmarkHealthError(
                "BNM-009 report_id is required",
                reason="missing_report_id",
            )
        raw_signals = report.get("signals")
        if not isinstance(raw_signals, (list, tuple)):
            raise BenchmarkHealthError(
                "BNM-009 signals must be a sequence",
                reason="invalid_signals",
            )
        signals = list(raw_signals)
    refuse_untracked_health_dimensions(signals)
    refuse_retired_without_retirement_signal(signals, task_retired=task_retired)
    return {
        "requirement_id": BNM009_REQUIREMENT_ID,
        "report_id": report_id,
        "dimensions": sorted(d.value for d in REQUIRED_HEALTH_DIMENSIONS),
        "tracked": True,
        "qualified": False,
    }
