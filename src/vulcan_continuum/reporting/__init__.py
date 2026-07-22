"""Continuum offline report surfaces (CLM-001/004/010, ADP-003, EVD-014)."""

from vulcan_continuum.reporting.report_card import (
    CLM010_LEGACY_CLAIM_ID,
    ContinuumReportCardError,
    EVD014_REQUIREMENT_ID,
    QualifiedEvidenceView,
    build_qualified_evidence_view,
    build_trial_report_card,
    refuse_invented_success_from_incomplete_evidence,
    refuse_missing_or_unknown_adapter_mode,
    refuse_unlabeled_legacy_continuum_pass,
    render_report_card_html,
    validate_continuum_claim_emission,
)

__all__ = [
    "CLM010_LEGACY_CLAIM_ID",
    "ContinuumReportCardError",
    "EVD014_REQUIREMENT_ID",
    "QualifiedEvidenceView",
    "build_qualified_evidence_view",
    "build_trial_report_card",
    "refuse_invented_success_from_incomplete_evidence",
    "refuse_missing_or_unknown_adapter_mode",
    "refuse_unlabeled_legacy_continuum_pass",
    "render_report_card_html",
    "validate_continuum_claim_emission",
]
