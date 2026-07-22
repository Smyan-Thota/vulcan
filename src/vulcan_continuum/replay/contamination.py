"""Counterfactual contamination identification (RPL-010).

Counterfactual comparisons MUST identify contamination from shared caches,
memory, provider state, or evaluator leakage.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

RPL010_REQUIREMENT_ID = "RPL-010"


class ContaminationSource(str, Enum):
    """Known contamination channels between counterfactual arms."""

    SHARED_CACHE = "shared_cache"
    MEMORY = "memory"
    PROVIDER_STATE = "provider_state"
    EVALUATOR_LEAKAGE = "evaluator_leakage"


class ContaminationStatus(str, Enum):
    """Assessment status for one contamination source."""

    ABSENT = "absent"
    PRESENT = "present"
    MITIGATED = "mitigated"
    UNASSESSED = "unassessed"


class ContaminationError(ValueError):
    """Raised when contamination is unidentified or unmitigated (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RPL010_REQUIREMENT_ID


@dataclass(frozen=True)
class ContaminationFinding:
    """One contamination-source assessment for a counterfactual comparison."""

    source: ContaminationSource
    status: ContaminationStatus
    evidence: tuple[str, ...] = field(default_factory=tuple)
    requirement_id: str = RPL010_REQUIREMENT_ID


@dataclass
class ContaminationScan:
    """Full contamination scan required before counterfactual comparison."""

    comparison_id: str
    findings: tuple[ContaminationFinding, ...] = field(default_factory=tuple)
    audit: list[str] = field(default_factory=list)
    requirement_id: str = RPL010_REQUIREMENT_ID


REQUIRED_CONTAMINATION_SOURCES: tuple[ContaminationSource, ...] = (
    ContaminationSource.SHARED_CACHE,
    ContaminationSource.MEMORY,
    ContaminationSource.PROVIDER_STATE,
    ContaminationSource.EVALUATOR_LEAKAGE,
)


def assess_contamination(
    *,
    source: ContaminationSource | str,
    status: ContaminationStatus | str,
    evidence: Sequence[str] = (),
) -> ContaminationFinding:
    """Record an assessment for one contamination source."""
    src = (
        source
        if isinstance(source, ContaminationSource)
        else ContaminationSource(str(source).strip().lower())
    )
    st = (
        status
        if isinstance(status, ContaminationStatus)
        else ContaminationStatus(str(status).strip().lower())
    )
    if st is ContaminationStatus.UNASSESSED:
        raise ContaminationError(
            f"RPL-010 refuses unassessed contamination source {src.value!r}",
            reason="unassessed_source",
        )
    if st is ContaminationStatus.PRESENT and not any(str(e).strip() for e in evidence):
        raise ContaminationError(
            f"RPL-010 present contamination {src.value!r} requires evidence notes",
            reason="missing_evidence",
        )
    return ContaminationFinding(
        source=src,
        status=st,
        evidence=tuple(e for e in evidence if str(e).strip()),
    )


def create_contamination_scan(
    comparison_id: str,
    *,
    findings: Sequence[ContaminationFinding],
) -> ContaminationScan:
    """Build a contamination scan covering required sources."""
    if not comparison_id.strip():
        raise ContaminationError("comparison_id is required", reason="missing_comparison_id")
    by_source = {f.source: f for f in findings}
    missing = [s.value for s in REQUIRED_CONTAMINATION_SOURCES if s not in by_source]
    if missing:
        raise ContaminationError(
            f"RPL-010 missing contamination assessments: {missing}",
            reason="incomplete_scan",
        )
    scan = ContaminationScan(
        comparison_id=comparison_id.strip(),
        findings=tuple(findings),
    )
    scan.audit.append("rpl010_scan_created")
    return scan


def refuse_contaminated_comparison(
    scan: ContaminationScan | None,
    *,
    allow_mitigated: bool = True,
) -> dict[str, Any]:
    """RPL-010: refuse comparisons with unassessed or present (unmitigated) contamination."""
    if scan is None:
        raise ContaminationError(
            "RPL-010 requires a contamination scan before counterfactual comparison",
            reason="missing_scan",
        )
    by_source = {f.source: f for f in scan.findings}
    missing = [s.value for s in REQUIRED_CONTAMINATION_SOURCES if s not in by_source]
    if missing:
        raise ContaminationError(
            f"RPL-010 incomplete contamination scan: {missing}",
            reason="incomplete_scan",
        )

    unassessed = [
        f.source.value
        for f in scan.findings
        if f.status is ContaminationStatus.UNASSESSED
    ]
    if unassessed:
        raise ContaminationError(
            f"RPL-010 unassessed contamination sources: {unassessed}",
            reason="unassessed_source",
        )

    present = [
        f.source.value
        for f in scan.findings
        if f.status is ContaminationStatus.PRESENT
    ]
    if present:
        raise ContaminationError(
            f"RPL-010 present contamination blocks comparison: {present}",
            reason="contamination_present",
        )

    mitigated = [
        f.source.value
        for f in scan.findings
        if f.status is ContaminationStatus.MITIGATED
    ]
    if mitigated and not allow_mitigated:
        raise ContaminationError(
            f"RPL-010 mitigated contamination not allowed for this comparison: {mitigated}",
            reason="contamination_present",
        )

    scan.audit.append("rpl010_comparison_cleared")
    return {
        "requirement_id": RPL010_REQUIREMENT_ID,
        "comparison_id": scan.comparison_id,
        "statuses": {f.source.value: f.status.value for f in scan.findings},
        "mitigated": mitigated,
        "audit": list(scan.audit),
    }


def contamination_payload(scan: ContaminationScan) -> dict[str, Any]:
    """Serialize contamination scan for evidence."""
    return {
        "comparison_id": scan.comparison_id,
        "findings": [
            {
                "source": f.source.value,
                "status": f.status.value,
                "evidence": list(f.evidence),
            }
            for f in scan.findings
        ],
        "audit": list(scan.audit),
        "requirement_id": RPL010_REQUIREMENT_ID,
    }


def identify_contamination_from_shared_state(
    *,
    shared_cache_keys: Sequence[str] = (),
    shared_memory_ids: Sequence[str] = (),
    shared_provider_session: bool = False,
    evaluator_saw_both_arms: bool = False,
) -> tuple[ContaminationFinding, ...]:
    """Derive contamination findings from shared-state signals (RPL-010)."""
    findings: list[ContaminationFinding] = []
    if shared_cache_keys:
        findings.append(
            assess_contamination(
                source=ContaminationSource.SHARED_CACHE,
                status=ContaminationStatus.PRESENT,
                evidence=tuple(f"shared_cache:{k}" for k in shared_cache_keys),
            )
        )
    else:
        findings.append(
            assess_contamination(
                source=ContaminationSource.SHARED_CACHE,
                status=ContaminationStatus.ABSENT,
            )
        )
    if shared_memory_ids:
        findings.append(
            assess_contamination(
                source=ContaminationSource.MEMORY,
                status=ContaminationStatus.PRESENT,
                evidence=tuple(f"shared_memory:{m}" for m in shared_memory_ids),
            )
        )
    else:
        findings.append(
            assess_contamination(
                source=ContaminationSource.MEMORY,
                status=ContaminationStatus.ABSENT,
            )
        )
    if shared_provider_session:
        findings.append(
            assess_contamination(
                source=ContaminationSource.PROVIDER_STATE,
                status=ContaminationStatus.PRESENT,
                evidence=("shared_provider_session",),
            )
        )
    else:
        findings.append(
            assess_contamination(
                source=ContaminationSource.PROVIDER_STATE,
                status=ContaminationStatus.ABSENT,
            )
        )
    if evaluator_saw_both_arms:
        findings.append(
            assess_contamination(
                source=ContaminationSource.EVALUATOR_LEAKAGE,
                status=ContaminationStatus.PRESENT,
                evidence=("evaluator_saw_both_arms",),
            )
        )
    else:
        findings.append(
            assess_contamination(
                source=ContaminationSource.EVALUATOR_LEAKAGE,
                status=ContaminationStatus.ABSENT,
            )
        )
    return tuple(findings)
