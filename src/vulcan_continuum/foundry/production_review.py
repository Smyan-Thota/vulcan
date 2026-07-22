"""Production-derived case privacy/consent/license review (BNM-010)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

BNM010_REQUIREMENT_ID = "BNM-010"


class ProductionReviewError(ValueError):
    """Raised when production-derived reuse lacks required review (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM010_REQUIREMENT_ID


class ReviewDimension(str, Enum):
    """BNM-010 review dimensions for production-derived cases."""

    PRIVACY = "privacy"
    CONSENT = "consent"
    LICENSE = "license"


@dataclass(frozen=True)
class ProductionDerivationReview:
    """Recorded review outcome before reusing a production-derived case."""

    case_id: str
    privacy_reviewed: bool
    consent_reviewed: bool
    license_reviewed: bool
    reviewer_id: str
    rationale: str
    requirement_id: str = BNM010_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.case_id.strip():
            raise ProductionReviewError(
                "BNM-010 case_id is required",
                reason="missing_case_id",
            )
        if not self.reviewer_id.strip() or not self.rationale.strip():
            raise ProductionReviewError(
                "BNM-010 reviewer_id and rationale are required",
                reason="missing_attribution",
            )
        if not (
            self.privacy_reviewed
            and self.consent_reviewed
            and self.license_reviewed
        ):
            raise ProductionReviewError(
                f"BNM-010 case {self.case_id!r} requires privacy, consent, and "
                "license review before reuse",
                reason="incomplete_review",
            )


def require_production_derivation_review(
    review: ProductionDerivationReview | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """BNM-010: production-derived cases MUST pass privacy/consent/license review."""
    if review is None:
        raise ProductionReviewError(
            "BNM-010 requires a production derivation review record",
            reason="missing_review",
        )
    if isinstance(review, Mapping):
        parsed = ProductionDerivationReview(
            case_id=str(review.get("case_id", "")),
            privacy_reviewed=bool(review.get("privacy_reviewed")),
            consent_reviewed=bool(review.get("consent_reviewed")),
            license_reviewed=bool(review.get("license_reviewed")),
            reviewer_id=str(review.get("reviewer_id", "")),
            rationale=str(review.get("rationale", "")),
        )
    else:
        parsed = review
    return {
        "requirement_id": BNM010_REQUIREMENT_ID,
        "case_id": parsed.case_id,
        "dimensions_reviewed": sorted(d.value for d in ReviewDimension),
        "reviewer_id": parsed.reviewer_id,
        "approved_for_reuse": True,
        "qualified": False,
    }


def refuse_production_case_without_review(
    *,
    origin_kind: str,
    review: ProductionDerivationReview | Mapping[str, Any] | None,
) -> None:
    """BNM-010: refuse reusing production-derived cases without completed review."""
    if origin_kind.strip().lower() not in {"production", "production_derived"}:
        return
    require_production_derivation_review(review)


def require_production_review_batch(
    reviews: Sequence[ProductionDerivationReview | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """Validate a batch of production derivation reviews."""
    if reviews is None or not reviews:
        raise ProductionReviewError(
            "BNM-010 requires at least one production derivation review",
            reason="missing_reviews",
        )
    payloads = [require_production_derivation_review(r) for r in reviews]
    return {
        "requirement_id": BNM010_REQUIREMENT_ID,
        "review_count": len(payloads),
        "qualified": False,
    }
