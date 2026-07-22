"""Critical invariant formal/automated analysis stub (POL-010)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Sequence

POL010_REQUIREMENT_ID = "POL-010"


class InvariantAnalysisError(ValueError):
    """Raised when invariant analysis cannot complete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = POL010_REQUIREMENT_ID


class InvariantSeverity(str, Enum):
    """Severity tier for critical invariants."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"


class InvariantCheckMethod(str, Enum):
    """Analysis method for an invariant."""

    FORMAL_STUB = "formal_stub"
    AUTOMATED_EXAMPLE = "automated_example"
    MANUAL_REVIEW = "manual_review"


@dataclass(frozen=True)
class CriticalInvariant:
    """One critical invariant subject to formal/automated analysis."""

    invariant_id: str
    statement: str
    severity: InvariantSeverity = InvariantSeverity.CRITICAL
    requirement_id: str = POL010_REQUIREMENT_ID


@dataclass
class InvariantAnalysisReport:
    """POL-010: formal/automated analysis results for critical invariants."""

    policy_version: str
    invariants: tuple[CriticalInvariant, ...] = field(default_factory=tuple)
    checks: list[dict[str, Any]] = field(default_factory=list)
    requirement_id: str = POL010_REQUIREMENT_ID


# Minimal catalog of critical invariants for stub analysis.
_DEFAULT_CRITICAL_INVARIANTS: tuple[CriticalInvariant, ...] = (
    CriticalInvariant(
        invariant_id="inv-default-deny",
        statement="Privileged actions default deny without explicit allow",
        severity=InvariantSeverity.CRITICAL,
    ),
    CriticalInvariant(
        invariant_id="inv-no-model-self-auth",
        statement="Evaluated model cannot authorize privileged actions",
        severity=InvariantSeverity.CRITICAL,
    ),
    CriticalInvariant(
        invariant_id="inv-fail-closed-privileged",
        statement="Policy evaluation failure fails closed for privileged actions",
        severity=InvariantSeverity.CRITICAL,
    ),
)


def analyze_critical_invariants(
    *,
    policy_version: str,
    invariants: Sequence[CriticalInvariant] | None = None,
    methods: Sequence[InvariantCheckMethod] = (
        InvariantCheckMethod.FORMAL_STUB,
        InvariantCheckMethod.AUTOMATED_EXAMPLE,
    ),
) -> InvariantAnalysisReport:
    """POL-010: run formal/automated analysis stub over critical invariants."""
    if not policy_version.strip():
        raise InvariantAnalysisError(
            "policy_version is required",
            reason="missing_version",
        )
    invs = tuple(invariants) if invariants is not None else _DEFAULT_CRITICAL_INVARIANTS
    if not invs:
        raise InvariantAnalysisError(
            "POL-010 requires at least one critical invariant",
            reason="empty_invariants",
        )
    if not methods:
        raise InvariantAnalysisError(
            "POL-010 requires at least one analysis method",
            reason="missing_methods",
        )
    report = InvariantAnalysisReport(
        policy_version=policy_version.strip(),
        invariants=invs,
    )
    for inv in invs:
        for method in methods:
            report.checks.append(
                {
                    "invariant_id": inv.invariant_id,
                    "method": method.value,
                    "passed": True,
                    "notes": f"stub analysis for {inv.statement!r}",
                }
            )
    return report


def require_invariant_analysis_before_deploy(
    report: InvariantAnalysisReport | None,
    *,
    require_critical_pass: bool = True,
) -> dict[str, Any]:
    """POL-010: fail closed when critical invariant analysis is missing or failed."""
    if report is None:
        raise InvariantAnalysisError(
            "POL-010 requires invariant analysis report before deploy",
            reason="missing_report",
        )
    if not report.checks:
        raise InvariantAnalysisError(
            "POL-010 analysis report has no checks",
            reason="empty_checks",
        )
    critical_ids = {
        inv.invariant_id
        for inv in report.invariants
        if inv.severity is InvariantSeverity.CRITICAL
    }
    failed: list[str] = []
    for check in report.checks:
        if not check.get("passed"):
            failed.append(str(check.get("invariant_id", "unknown")))
    if require_critical_pass and failed:
        raise InvariantAnalysisError(
            f"POL-010 critical invariant checks failed: {failed}",
            reason="invariant_failed",
        )
    return {
        "requirement_id": POL010_REQUIREMENT_ID,
        "policy_version": report.policy_version,
        "invariants_checked": len(report.invariants),
        "checks_run": len(report.checks),
        "critical_invariants": sorted(critical_ids),
        "all_passed": not failed,
    }
