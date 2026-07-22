"""Continuum report card tests (CLM-010, ADP-003, EVD-014)."""

from __future__ import annotations

import pytest

from vulcan_continuum.claims import label_legacy_fixture_evidence
from vulcan_continuum.reporting import (
    CLM010_LEGACY_CLAIM_ID,
    ContinuumReportCardError,
    build_qualified_evidence_view,
    build_trial_report_card,
    refuse_missing_or_unknown_adapter_mode,
    refuse_unlabeled_legacy_continuum_pass,
    render_report_card_html,
    validate_continuum_claim_emission,
)


def _qualified_pass(*, trial_id: str = "trial-rc-001", run_id: str = "run-rc-001"):
    return build_qualified_evidence_view(
        trial_id=trial_id,
        run_id=run_id,
        evidence_complete=True,
        success_evidenced=True,
        success_state="PASS",
        evidence_links=["episode://qualified"],
    )


def test_report_card_surfaces_adapter_mode_prominently() -> None:
    cards = [
        {"ADAPTER_MODE": "live", "status": "success", "outcome_kind": "task_success"},
        {"ADAPTER_MODE": "simulated", "status": "success", "outcome_kind": "task_success"},
    ]
    report = build_trial_report_card(
        trial_id="trial-rc-001",
        run_id="run-rc-001",
        trial_result_cards=cards,
    )
    assert report["ADAPTER_MODE"] == "simulated"
    assert report["adapter_mode_prominent"] is True
    assert report["adapter_modes"] == ["live", "simulated"]

    html = render_report_card_html(report)
    assert "ADAPTER_MODE=simulated" in html
    assert "ADAPTER_MODE (prominent)" in html
    assert "remote" not in html.lower() or "no remote" not in html.lower()


def test_refuse_unlabeled_legacy_fixture_pass() -> None:
    episode = {"fixture_id": "f1", "harness": "legacy-v0.1"}
    with pytest.raises(ContinuumReportCardError, match="CLM-010"):
        refuse_unlabeled_legacy_continuum_pass({**episode, "binary_label": "PASS"})


def test_labeled_legacy_fixture_pass_allowed_with_clm010() -> None:
    episode = label_legacy_fixture_evidence(
        {"fixture_id": "f3_test_failure", "harness": "legacy-v0.1"},
        fixture_id="f3_test_failure",
    )
    emission = validate_continuum_claim_emission(
        episode,
        label="PASS",
        predicates=["legacy_fixture_oracle"],
        evidence_links=["episode://f3"],
    )
    assert emission["label"] == "PASS"
    assert emission["live_agent_effectiveness"] is False

    report = build_trial_report_card(
        trial_id="trial-legacy",
        run_id="run-legacy",
        trial_result_cards=[{"ADAPTER_MODE": "recorded", "status": "success"}],
        binary_label="PASS",
        episode=episode,
        predicates=["legacy_fixture_oracle"],
        evidence_links=["episode://f3"],
        qualified_evidence=_qualified_pass(trial_id="trial-legacy", run_id="run-legacy"),
    )
    assert report["legacy_fixture_evidence"] is True
    assert report["legacy_claim_id"] == CLM010_LEGACY_CLAIM_ID
    assert report["live_agent_effectiveness"] is False

    html = render_report_card_html(report)
    assert "CLM-010" in html
    assert "legacy fixture-specific" in html
    assert "live-agent Continuum effectiveness" in html


def test_build_report_refuses_unlabeled_legacy_pass() -> None:
    episode = {"fixture_id": "f2", "harness": "legacy-v0.1"}
    with pytest.raises(ContinuumReportCardError, match="EVD-014|CLM-010"):
        build_trial_report_card(
            trial_id="trial-bad",
            run_id="run-bad",
            trial_result_cards=[],
            binary_label="PASS",
            episode=episode,
            predicates=["oracle"],
            evidence_links=["ev-1"],
        )


def test_non_pass_legacy_episode_does_not_require_clm010_label() -> None:
    episode = {"fixture_id": "f1", "harness": "legacy-v0.1"}
    report = build_trial_report_card(
        trial_id="trial-fail",
        run_id="run-fail",
        trial_result_cards=[{"ADAPTER_MODE": "recorded", "status": "failed"}],
        binary_label="FAIL",
        episode=episode,
    )
    assert report["binary_claim"]["label"] == "FAIL"


def test_refuse_missing_adapter_mode_when_interactions_present() -> None:
    with pytest.raises(ContinuumReportCardError, match="missing ADAPTER_MODE"):
        build_trial_report_card(
            trial_id="trial-nomode",
            run_id="run-nomode",
            trial_result_cards=[{"status": "success", "outcome_kind": "task_success"}],
        )


def test_refuse_unknown_adapter_mode_literal() -> None:
    with pytest.raises(ContinuumReportCardError, match="missing/unknown"):
        refuse_missing_or_unknown_adapter_mode(
            [{"ADAPTER_MODE": "unknown", "status": "success"}]
        )
    with pytest.raises(ContinuumReportCardError, match="not a known AdapterMode"):
        build_trial_report_card(
            trial_id="trial-bogus",
            run_id="run-bogus",
            trial_result_cards=[{"ADAPTER_MODE": "live-ish", "status": "success"}],
        )


def test_empty_interactions_allow_none_mode() -> None:
    report = build_trial_report_card(
        trial_id="trial-empty",
        run_id="run-empty",
        trial_result_cards=[],
    )
    assert report["ADAPTER_MODE"] == "none"


def test_evd014_refuses_pass_without_qualified_evidence() -> None:
    with pytest.raises(ContinuumReportCardError, match="EVD-014"):
        build_trial_report_card(
            trial_id="trial-infer",
            run_id="run-infer",
            trial_result_cards=[{"ADAPTER_MODE": "live", "status": "success"}],
            binary_label="PASS",
            predicates=["p1"],
            evidence_links=["e1"],
        )


def test_evd014_refuses_pass_when_capture_gaps_present() -> None:
    view = build_qualified_evidence_view(
        trial_id="trial-gap",
        run_id="run-gap",
        evidence_complete=False,
        gaps=["usage_missing"],
    )
    with pytest.raises(ContinuumReportCardError, match="EVD-014"):
        build_trial_report_card(
            trial_id="trial-gap",
            run_id="run-gap",
            trial_result_cards=[{"ADAPTER_MODE": "live", "status": "success"}],
            binary_label="SUCCESS",
            predicates=["p1"],
            evidence_links=["e1"],
            qualified_evidence=view,
        )
