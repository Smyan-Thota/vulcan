"""Independent-reviewer agreement analysis for the W0 vignette experiment.

This module computes agreement from separately supplied reviewer labels. It
does not manufacture labels from the vignette's expected answer and it never
turns agreement into a qualification decision by itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Any, Iterable, Mapping, Sequence

EVL_W0_REQUIREMENT_ID = "EVL-W0-AGREEMENT"
AGREEMENT_FIELDS = (
    "claim_ladder_step",
    "run_kind",
    "outcome",
    "exclusion",
)


class ReviewerAgreementError(ValueError):
    """Raised when reviewer labels cannot support an agreement analysis."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL_W0_REQUIREMENT_ID


@dataclass(frozen=True)
class ReviewerLabel:
    """One reviewer's classification of one preregistered vignette."""

    reviewer_id: str
    vignette_id: str
    claim_ladder_step: str
    run_kind: str
    outcome: str
    exclusion: str

    def __post_init__(self) -> None:
        for field_name in ("reviewer_id", "vignette_id", *AGREEMENT_FIELDS):
            value = str(getattr(self, field_name)).strip()
            if not value:
                raise ReviewerAgreementError(
                    f"{field_name} must be non-empty", reason="empty_label_field"
                )
            object.__setattr__(self, field_name, value)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ReviewerLabel":
        """Build a label from a reviewer submission without extra fields."""
        fields = ("reviewer_id", "vignette_id", *AGREEMENT_FIELDS)
        missing = [key for key in fields if key not in raw]
        if missing:
            raise ReviewerAgreementError(
                f"reviewer label missing fields: {', '.join(missing)}",
                reason="incomplete_label",
            )
        return cls(**{key: str(raw[key]) for key in fields})

    def to_dict(self) -> dict[str, str]:
        return {
            "reviewer_id": self.reviewer_id,
            "vignette_id": self.vignette_id,
            **{field: getattr(self, field) for field in AGREEMENT_FIELDS},
        }


@dataclass(frozen=True)
class ReviewerAgreementReport:
    """Pairwise agreement result, retaining disagreements for adjudication."""

    experiment_id: str
    expected_vignette_ids: tuple[str, ...]
    reviewer_ids: tuple[str, ...]
    pair_count: int
    field_comparisons: int
    field_agreement_counts: dict[str, int]
    exact_agreement_count: int
    disagreements: tuple[dict[str, Any], ...]

    @property
    def field_agreement_rates(self) -> dict[str, float]:
        denominator = self.pair_count * len(self.expected_vignette_ids)
        if denominator == 0:
            return {field: 0.0 for field in AGREEMENT_FIELDS}
        return {
            field: self.field_agreement_counts.get(field, 0) / denominator
            for field in AGREEMENT_FIELDS
        }

    @property
    def exact_agreement_rate(self) -> float:
        if self.pair_count == 0:
            return 0.0
        return self.exact_agreement_count / self.pair_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "vulcan_continuum.reviewer_agreement.v1",
            "requirement_id": EVL_W0_REQUIREMENT_ID,
            "experiment_id": self.experiment_id,
            "expected_vignette_ids": list(self.expected_vignette_ids),
            "reviewer_ids": list(self.reviewer_ids),
            "pair_count": self.pair_count,
            "field_comparisons": self.field_comparisons,
            "field_agreement_counts": dict(self.field_agreement_counts),
            "field_agreement_rates": self.field_agreement_rates,
            "exact_agreement_count": self.exact_agreement_count,
            "exact_agreement_rate": self.exact_agreement_rate,
            "disagreements": list(self.disagreements),
        }


def analyze_reviewer_agreement(
    labels: Iterable[ReviewerLabel | Mapping[str, Any]],
    *,
    expected_vignette_ids: Sequence[str],
    experiment_id: str,
    minimum_reviewers: int = 2,
) -> ReviewerAgreementReport:
    """Compute pairwise agreement from complete, independent label sets.

    Every reviewer must classify every expected vignette. Missing labels,
    duplicate submissions, and one-reviewer runs fail closed instead of being
    treated as agreement.
    """
    experiment_id = experiment_id.strip()
    if not experiment_id:
        raise ReviewerAgreementError(
            "experiment_id is required", reason="missing_experiment_id"
        )
    expected = tuple(dict.fromkeys(str(value).strip() for value in expected_vignette_ids))
    if not expected or any(not value for value in expected):
        raise ReviewerAgreementError(
            "expected_vignette_ids must be non-empty", reason="missing_vignettes"
        )
    if minimum_reviewers < 2:
        raise ReviewerAgreementError(
            "minimum_reviewers must be at least 2",
            reason="insufficient_reviewer_policy",
        )

    normalized = [
        raw if isinstance(raw, ReviewerLabel) else ReviewerLabel.from_mapping(raw)
        for raw in labels
    ]
    reviewers = tuple(sorted({label.reviewer_id for label in normalized}))
    if len(reviewers) < minimum_reviewers:
        raise ReviewerAgreementError(
            f"need at least {minimum_reviewers} distinct reviewers; got {len(reviewers)}",
            reason="insufficient_reviewers",
        )

    expected_set = set(expected)
    by_reviewer: dict[str, dict[str, ReviewerLabel]] = {
        reviewer: {} for reviewer in reviewers
    }
    for label in normalized:
        if label.vignette_id not in expected_set:
            raise ReviewerAgreementError(
                f"reviewer {label.reviewer_id!r} labeled unknown vignette "
                f"{label.vignette_id!r}",
                reason="unknown_vignette",
            )
        if label.vignette_id in by_reviewer[label.reviewer_id]:
            raise ReviewerAgreementError(
                f"duplicate label for reviewer {label.reviewer_id!r}, "
                f"vignette {label.vignette_id!r}",
                reason="duplicate_label",
            )
        by_reviewer[label.reviewer_id][label.vignette_id] = label

    for reviewer, reviewer_labels in by_reviewer.items():
        missing = expected_set - set(reviewer_labels)
        if missing:
            raise ReviewerAgreementError(
                f"reviewer {reviewer!r} is missing vignettes: "
                f"{', '.join(sorted(missing))}",
                reason="incomplete_reviewer_set",
            )

    field_counts = {field: 0 for field in AGREEMENT_FIELDS}
    disagreements: list[dict[str, Any]] = []
    exact_count = 0
    pairs = tuple(combinations(reviewers, 2))
    for left_reviewer, right_reviewer in pairs:
        exact_pair = True
        for vignette_id in expected:
            left = by_reviewer[left_reviewer][vignette_id]
            right = by_reviewer[right_reviewer][vignette_id]
            mismatched = {
                field: {"left": getattr(left, field), "right": getattr(right, field)}
                for field in AGREEMENT_FIELDS
                if getattr(left, field) != getattr(right, field)
            }
            if mismatched:
                exact_pair = False
                disagreements.append(
                    {
                        "left_reviewer": left_reviewer,
                        "right_reviewer": right_reviewer,
                        "vignette_id": vignette_id,
                        "fields": mismatched,
                    }
                )
            for field in AGREEMENT_FIELDS:
                if getattr(left, field) == getattr(right, field):
                    field_counts[field] += 1
        if exact_pair:
            exact_count += 1

    return ReviewerAgreementReport(
        experiment_id=experiment_id,
        expected_vignette_ids=expected,
        reviewer_ids=reviewers,
        pair_count=len(pairs),
        field_comparisons=len(pairs) * len(expected) * len(AGREEMENT_FIELDS),
        field_agreement_counts=field_counts,
        exact_agreement_count=exact_count,
        disagreements=tuple(disagreements),
    )


def require_agreement_threshold(
    report: ReviewerAgreementReport,
    *,
    minimum_exact_rate: float,
    minimum_field_rates: Mapping[str, float] | None = None,
) -> ReviewerAgreementReport:
    """Fail closed when preregistered reviewer-agreement thresholds are missed."""
    if not 0.0 <= minimum_exact_rate <= 1.0:
        raise ReviewerAgreementError(
            "minimum_exact_rate must be between 0 and 1", reason="invalid_threshold"
        )
    if report.exact_agreement_rate < minimum_exact_rate:
        raise ReviewerAgreementError(
            f"exact agreement {report.exact_agreement_rate:.4f} is below "
            f"threshold {minimum_exact_rate:.4f}",
            reason="exact_agreement_below_threshold",
        )
    for field, threshold in (minimum_field_rates or {}).items():
        if field not in AGREEMENT_FIELDS:
            raise ReviewerAgreementError(
                f"unknown agreement field {field!r}", reason="unknown_threshold_field"
            )
        if not 0.0 <= threshold <= 1.0:
            raise ReviewerAgreementError(
                f"threshold for {field!r} must be between 0 and 1",
                reason="invalid_threshold",
            )
        actual = report.field_agreement_rates[field]
        if actual < threshold:
            raise ReviewerAgreementError(
                f"{field} agreement {actual:.4f} is below threshold {threshold:.4f}",
                reason=f"{field}_agreement_below_threshold",
            )
    return report

