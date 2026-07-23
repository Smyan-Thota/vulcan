"""Tests for independent W0 reviewer-agreement analysis."""

from __future__ import annotations

import pytest

from vulcan_continuum.evaluation.reviewer_agreement import (
    ReviewerAgreementError,
    ReviewerLabel,
    analyze_reviewer_agreement,
    require_agreement_threshold,
)
from vulcan_continuum.vignettes import load_w0_vignettes


def _labels(reviewer_id: str, vignette_ids: list[str]) -> list[ReviewerLabel]:
    return [
        ReviewerLabel(
            reviewer_id=reviewer_id,
            vignette_id=vignette_id,
            claim_ladder_step="conformance",
            run_kind="legacy_synthetic",
            outcome="task_success",
            exclusion="none",
        )
        for vignette_id in vignette_ids
    ]


def test_reviewer_agreement_requires_complete_independent_sets() -> None:
    vignette_ids = [v.vignette_id for v in load_w0_vignettes()]
    report = analyze_reviewer_agreement(
        [*_labels("reviewer-a", vignette_ids), *_labels("reviewer-b", vignette_ids)],
        expected_vignette_ids=vignette_ids,
        experiment_id="EXP-W0-CLAIM-TAXONOMY-001",
    )

    assert report.reviewer_ids == ("reviewer-a", "reviewer-b")
    assert report.pair_count == 1
    assert report.exact_agreement_rate == 1.0
    assert all(rate == 1.0 for rate in report.field_agreement_rates.values())
    assert require_agreement_threshold(report, minimum_exact_rate=1.0) is report


def test_reviewer_agreement_retains_disagreement_and_fails_threshold() -> None:
    vignette_ids = [v.vignette_id for v in load_w0_vignettes()]
    labels = [*_labels("reviewer-a", vignette_ids), *_labels("reviewer-b", vignette_ids)]
    labels[-1] = ReviewerLabel(
        reviewer_id="reviewer-b",
        vignette_id=vignette_ids[-1],
        claim_ladder_step="detection",
        run_kind="legacy_synthetic",
        outcome="task_success",
        exclusion="none",
    )

    report = analyze_reviewer_agreement(
        labels,
        expected_vignette_ids=vignette_ids,
        experiment_id="EXP-W0-CLAIM-TAXONOMY-001",
    )
    assert report.exact_agreement_rate == 0.0
    assert len(report.disagreements) == 1
    with pytest.raises(ReviewerAgreementError, match="below threshold"):
        require_agreement_threshold(report, minimum_exact_rate=1.0)


def test_reviewer_agreement_rejects_duplicate_or_missing_labels() -> None:
    vignette_ids = [v.vignette_id for v in load_w0_vignettes()]
    labels = _labels("reviewer-a", vignette_ids) + _labels("reviewer-b", vignette_ids[:-1])
    with pytest.raises(ReviewerAgreementError, match="missing vignettes"):
        analyze_reviewer_agreement(
            labels,
            expected_vignette_ids=vignette_ids,
            experiment_id="EXP-W0-CLAIM-TAXONOMY-001",
        )

