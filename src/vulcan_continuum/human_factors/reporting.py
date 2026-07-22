"""Report accessibility, stable IDs, limitations placement, adjudicators (HUM-005..009)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from vulcan_continuum.human_factors.controls import HumanFactorsError

HUM005_REQUIREMENT_ID = "HUM-005"
HUM006_REQUIREMENT_ID = "HUM-006"
HUM007_REQUIREMENT_ID = "HUM-007"
HUM008_REQUIREMENT_ID = "HUM-008"
HUM009_REQUIREMENT_ID = "HUM-009"


@dataclass(frozen=True)
class DualChannelReport:
    """HUM-005: machine-readable + human-readable from the same qualified source."""

    source_id: str
    source_digest: str
    machine_readable: Mapping[str, Any]
    human_readable_summary: str
    requirement_id: str = HUM005_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.source_id.strip() or len(self.source_digest) != 64:
            raise HumanFactorsError(
                "HUM-005 source_id and 64-char source_digest are required",
                reason="incomplete_source",
                requirement_id=HUM005_REQUIREMENT_ID,
            )
        if not self.machine_readable:
            raise HumanFactorsError(
                "HUM-005 machine_readable data is required",
                reason="missing_machine_readable",
                requirement_id=HUM005_REQUIREMENT_ID,
            )
        if not self.human_readable_summary.strip():
            raise HumanFactorsError(
                "HUM-005 human_readable_summary is required",
                reason="missing_human_readable",
                requirement_id=HUM005_REQUIREMENT_ID,
            )
        mr_source = str(self.machine_readable.get("source_digest", ""))
        if mr_source and mr_source != self.source_digest:
            raise HumanFactorsError(
                "HUM-005 machine-readable source_digest diverges from qualified source",
                reason="source_divergence",
                requirement_id=HUM005_REQUIREMENT_ID,
            )


def require_dual_channel_report(
    report: DualChannelReport | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """HUM-005: require accessible machine + human channels from same source."""
    if report is None:
        raise HumanFactorsError(
            "HUM-005 requires a dual-channel report",
            reason="missing_report",
            requirement_id=HUM005_REQUIREMENT_ID,
        )
    parsed = (
        report
        if isinstance(report, DualChannelReport)
        else DualChannelReport(
            source_id=str(report.get("source_id", "")),
            source_digest=str(report.get("source_digest", "")),
            machine_readable=dict(report.get("machine_readable") or {}),
            human_readable_summary=str(report.get("human_readable_summary", "")),
        )
    )
    return {
        "requirement_id": HUM005_REQUIREMENT_ID,
        "source_id": parsed.source_id,
        "source_digest": parsed.source_digest,
        "has_machine_readable": True,
        "has_human_readable": True,
        "qualified": False,
    }


@dataclass
class StableIdentifierRegistry:
    """HUM-006: unique stable identifiers for aggregate report anchors."""

    assigned: dict[str, str] = field(default_factory=dict)
    requirement_id: str = HUM006_REQUIREMENT_ID

    def allocate(self, *, logical_key: str, stable_id: str) -> str:
        if not logical_key.strip() or not stable_id.strip():
            raise HumanFactorsError(
                "HUM-006 logical_key and stable_id are required",
                reason="missing_identifier",
                requirement_id=HUM006_REQUIREMENT_ID,
            )
        existing_key = self.assigned.get(stable_id)
        if existing_key is not None and existing_key != logical_key:
            raise HumanFactorsError(
                f"HUM-006 ambiguous duplicate anchor {stable_id!r} for "
                f"{existing_key!r} and {logical_key!r}",
                reason="duplicate_anchor",
                requirement_id=HUM006_REQUIREMENT_ID,
            )
        for sid, key in self.assigned.items():
            if key == logical_key and sid != stable_id:
                raise HumanFactorsError(
                    f"HUM-006 logical_key {logical_key!r} already has stable id "
                    f"{sid!r}; refusing alternate {stable_id!r}",
                    reason="unstable_identifier",
                    requirement_id=HUM006_REQUIREMENT_ID,
                )
        self.assigned[stable_id] = logical_key
        return stable_id


def require_unique_stable_identifiers(
    registry: StableIdentifierRegistry,
    *,
    entries: Sequence[Mapping[str, str]],
) -> dict[str, Any]:
    """HUM-006: allocate unique stable IDs; refuse ambiguous duplicates."""
    if not entries:
        raise HumanFactorsError(
            "HUM-006 requires aggregate report identifier entries",
            reason="missing_entries",
            requirement_id=HUM006_REQUIREMENT_ID,
        )
    allocated: list[str] = []
    for entry in entries:
        allocated.append(
            registry.allocate(
                logical_key=str(entry.get("logical_key", "")),
                stable_id=str(entry.get("stable_id", "")),
            )
        )
    return {
        "requirement_id": HUM006_REQUIREMENT_ID,
        "stable_ids": allocated,
        "unique": True,
        "qualified": False,
    }


REQUIRED_NEAR_POSITIVE_SECTIONS: frozenset[str] = frozenset(
    {
        "limitations",
        "capture_gaps",
        "invalidated_claims",
        "incidents",
        "negative_results",
    }
)


@dataclass(frozen=True)
class ReportWithLimitations:
    """HUM-007: limitations and negatives placed near positive metrics."""

    positive_metrics: Mapping[str, Any]
    limitations: Sequence[str]
    capture_gaps: Sequence[str]
    invalidated_claims: Sequence[str]
    incidents: Sequence[str]
    negative_results: Sequence[str]
    limitations_adjacent_to_positives: bool
    requirement_id: str = HUM007_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.positive_metrics:
            raise HumanFactorsError(
                "HUM-007 positive_metrics are required for adjacency check",
                reason="missing_positives",
                requirement_id=HUM007_REQUIREMENT_ID,
            )
        if not self.limitations_adjacent_to_positives:
            raise HumanFactorsError(
                "HUM-007 limitations/gaps/negatives MUST be shown near positives",
                reason="limitations_not_adjacent",
                requirement_id=HUM007_REQUIREMENT_ID,
            )


def require_limitations_near_positives(
    report: ReportWithLimitations | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """HUM-007: require limitations/gaps/incidents/negatives near positives."""
    if report is None:
        raise HumanFactorsError(
            "HUM-007 requires a report with limitations near positives",
            reason="missing_report",
            requirement_id=HUM007_REQUIREMENT_ID,
        )
    parsed = (
        report
        if isinstance(report, ReportWithLimitations)
        else ReportWithLimitations(
            positive_metrics=dict(report.get("positive_metrics") or {}),
            limitations=tuple(str(x) for x in (report.get("limitations") or ())),
            capture_gaps=tuple(str(x) for x in (report.get("capture_gaps") or ())),
            invalidated_claims=tuple(
                str(x) for x in (report.get("invalidated_claims") or ())
            ),
            incidents=tuple(str(x) for x in (report.get("incidents") or ())),
            negative_results=tuple(
                str(x) for x in (report.get("negative_results") or ())
            ),
            limitations_adjacent_to_positives=bool(
                report.get("limitations_adjacent_to_positives")
            ),
        )
    )
    present_sections = {
        name
        for name, values in (
            ("limitations", parsed.limitations),
            ("capture_gaps", parsed.capture_gaps),
            ("invalidated_claims", parsed.invalidated_claims),
            ("incidents", parsed.incidents),
            ("negative_results", parsed.negative_results),
        )
        if values
    }
    missing = sorted(REQUIRED_NEAR_POSITIVE_SECTIONS - present_sections)
    if missing:
        raise HumanFactorsError(
            f"HUM-007 missing near-positive sections: {missing}",
            reason="incomplete_near_positive_sections",
            requirement_id=HUM007_REQUIREMENT_ID,
        )
    return {
        "requirement_id": HUM007_REQUIREMENT_ID,
        "sections": sorted(present_sections),
        "adjacent_to_positives": True,
        "qualified": False,
    }


@dataclass(frozen=True)
class AdjudicatorMetrics:
    """HUM-008: human adjudicator agreement/uncertainty/training/conflicts/escalation."""

    cohort_id: str
    agreement_rate: float
    uncertainty_rate: float
    training_completion_rate: float
    conflict_count: int
    escalation_count: int
    requirement_id: str = HUM008_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.cohort_id.strip():
            raise HumanFactorsError(
                "HUM-008 cohort_id is required",
                reason="missing_cohort_id",
                requirement_id=HUM008_REQUIREMENT_ID,
            )
        for name in (
            "agreement_rate",
            "uncertainty_rate",
            "training_completion_rate",
        ):
            value = float(getattr(self, name))
            if value < 0.0 or value > 1.0:
                raise HumanFactorsError(
                    f"HUM-008 {name} must be in [0, 1]",
                    reason="invalid_rate",
                    requirement_id=HUM008_REQUIREMENT_ID,
                )
        if self.conflict_count < 0 or self.escalation_count < 0:
            raise HumanFactorsError(
                "HUM-008 conflict_count and escalation_count must be >= 0",
                reason="invalid_count",
                requirement_id=HUM008_REQUIREMENT_ID,
            )


def require_adjudicator_metrics(
    metrics: AdjudicatorMetrics | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """HUM-008: require measured adjudicator agreement and escalation metrics."""
    if metrics is None:
        raise HumanFactorsError(
            "HUM-008 requires adjudicator metrics",
            reason="missing_metrics",
            requirement_id=HUM008_REQUIREMENT_ID,
        )
    parsed = (
        metrics
        if isinstance(metrics, AdjudicatorMetrics)
        else AdjudicatorMetrics(
            cohort_id=str(metrics.get("cohort_id", "")),
            agreement_rate=float(metrics.get("agreement_rate", -1)),
            uncertainty_rate=float(metrics.get("uncertainty_rate", -1)),
            training_completion_rate=float(
                metrics.get("training_completion_rate", -1)
            ),
            conflict_count=int(metrics.get("conflict_count", -1)),
            escalation_count=int(metrics.get("escalation_count", -1)),
        )
    )
    return {
        "requirement_id": HUM008_REQUIREMENT_ID,
        "cohort_id": parsed.cohort_id,
        "agreement_rate": parsed.agreement_rate,
        "uncertainty_rate": parsed.uncertainty_rate,
        "training_completion_rate": parsed.training_completion_rate,
        "conflict_count": parsed.conflict_count,
        "escalation_count": parsed.escalation_count,
        "qualified": False,
    }


REQUIRED_A11Y_CHECKS: frozenset[str] = frozenset(
    {
        "keyboard_operable",
        "screen_reader_labels",
        "contrast",
        "focus_visible",
        "locale_string_externalized",
    }
)


@dataclass(frozen=True)
class AccessibilityValidation:
    """HUM-009: accessibility and localization validation for critical controls."""

    surface_id: str
    checks: Mapping[str, bool]
    locales_validated: tuple[str, ...]
    requirement_id: str = HUM009_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.surface_id.strip():
            raise HumanFactorsError(
                "HUM-009 surface_id is required",
                reason="missing_surface_id",
                requirement_id=HUM009_REQUIREMENT_ID,
            )
        present = {k.strip().lower() for k in self.checks}
        missing = sorted(REQUIRED_A11Y_CHECKS - present)
        if missing:
            raise HumanFactorsError(
                f"HUM-009 missing accessibility checks: {missing}",
                reason="incomplete_a11y_checks",
                requirement_id=HUM009_REQUIREMENT_ID,
            )
        failed = sorted(k for k, ok in self.checks.items() if not ok)
        if failed:
            raise HumanFactorsError(
                f"HUM-009 accessibility checks failed: {failed}",
                reason="a11y_check_failed",
                requirement_id=HUM009_REQUIREMENT_ID,
            )
        if not self.locales_validated:
            raise HumanFactorsError(
                "HUM-009 locales_validated is required",
                reason="missing_locales",
                requirement_id=HUM009_REQUIREMENT_ID,
            )


def require_accessibility_validation(
    validation: AccessibilityValidation | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """HUM-009: require accessibility/localization validation on critical surfaces."""
    if validation is None:
        raise HumanFactorsError(
            "HUM-009 requires accessibility validation",
            reason="missing_validation",
            requirement_id=HUM009_REQUIREMENT_ID,
        )
    parsed = (
        validation
        if isinstance(validation, AccessibilityValidation)
        else AccessibilityValidation(
            surface_id=str(validation.get("surface_id", "")),
            checks={
                str(k): bool(v) for k, v in dict(validation.get("checks") or {}).items()
            },
            locales_validated=tuple(
                str(x) for x in (validation.get("locales_validated") or ())
            ),
        )
    )
    return {
        "requirement_id": HUM009_REQUIREMENT_ID,
        "surface_id": parsed.surface_id,
        "checks_passed": sorted(parsed.checks),
        "locales_validated": list(parsed.locales_validated),
        "qualified": False,
    }
