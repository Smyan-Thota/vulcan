"""EVD-014 qualified evidence API — no invented success."""

from __future__ import annotations

import pytest

from vulcan_continuum.evidence import (
    EvidenceQualificationStatus,
    QualifiedEvidenceError,
    build_qualified_evidence_view,
    refuse_inferred_success_label,
    require_qualified_evidence_for_report,
)


def test_build_complete_success_view() -> None:
    view = build_qualified_evidence_view(
        trial_id="t1",
        run_id="r1",
        evidence_complete=True,
        success_evidenced=True,
        success_state="PASS",
        evidence_links=["ev://1"],
    )
    assert view.status is EvidenceQualificationStatus.COMPLETE
    assert view.is_reportable_success
    refuse_inferred_success_label(view, proposed_label="PASS")


def test_refuse_success_on_incomplete_evidence() -> None:
    with pytest.raises(QualifiedEvidenceError, match="EVD-014"):
        build_qualified_evidence_view(
            trial_id="t2",
            run_id="r2",
            evidence_complete=False,
            success_evidenced=True,
            success_state="PASS",
            gaps=["missing_model_response"],
        )


def test_incomplete_view_blocks_pass_label() -> None:
    view = build_qualified_evidence_view(
        trial_id="t3",
        run_id="r3",
        evidence_complete=False,
        gaps=["capture_gap:usage"],
    )
    with pytest.raises(QualifiedEvidenceError, match="EVD-014"):
        refuse_inferred_success_label(view, proposed_label="SUCCESS")


def test_require_qualified_view_for_success_report() -> None:
    with pytest.raises(QualifiedEvidenceError, match="QualifiedEvidenceView"):
        require_qualified_evidence_for_report(None, proposed_label="PASS")
