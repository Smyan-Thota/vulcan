"""Tests for the CCR chaos campaign runner (P5.2).

A campaign runs N seeded chaos drills end-to-end and persists per-drill
evidence (chaos bundle, drop-attribution verdict, sealed attribution bundle,
property verdicts) plus a campaign summary. These tests reuse one campaign of
six drills via a module-scoped fixture so the whole module stays under ~3 min.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from vulcan_continuum.ccr.campaign import (
    CampaignSummary,
    DrillRow,
    run_campaign,
)
from vulcan_continuum.ccr.certified_verify import certified_verify
from vulcan_continuum.ccr.chaos import ChaosOperator
from vulcan_continuum.evidence.bundle import DisconnectedVerifier
from vulcan_continuum.evidence.signing import SignatureStatus


@dataclass(frozen=True)
class _CampaignCase:
    out_root: Path
    summary: CampaignSummary

    def bundle(self, row: DrillRow) -> Path:
        return self.out_root / row.bundle_dir

    def attribution(self, row: DrillRow) -> Path:
        return self.out_root / f"{row.bundle_dir}_attribution"


@pytest.fixture(scope="module")
def campaign(tmp_path_factory: pytest.TempPathFactory) -> _CampaignCase:
    out_root = tmp_path_factory.mktemp("campaign")
    summary = run_campaign(out_root, n_drills=6, base_seed=7)
    return _CampaignCase(out_root=out_root, summary=summary)


# --------------------------------------------------------------------------- #
# 1. Six rows, summary.json round-trips, operators round-robin (rows 0,3 sabotage).
# --------------------------------------------------------------------------- #


def test_campaign_shape_and_roundtrip(campaign: _CampaignCase) -> None:
    summary = campaign.summary
    assert len(summary.rows) == 6
    assert summary.drills == 6

    expected_ops = [
        ChaosOperator.SABOTAGE_STEP.value,
        ChaosOperator.GARBAGE_COMMAND.value,
        ChaosOperator.DISALLOWED_COMMAND.value,
    ]
    for i, row in enumerate(summary.rows):
        assert row.operator == expected_ops[i % 3]
    assert summary.rows[0].operator == ChaosOperator.SABOTAGE_STEP.value
    assert summary.rows[3].operator == ChaosOperator.SABOTAGE_STEP.value

    summary_path = campaign.out_root / "summary.json"
    assert summary_path.is_file()
    reloaded = CampaignSummary.model_validate_json(summary_path.read_text())
    assert reloaded == summary


# --------------------------------------------------------------------------- #
# 2. Every drill bundle passes certified_verify (unsigned) with reexecution_ok.
# --------------------------------------------------------------------------- #


def test_every_drill_bundle_reexecutes(campaign: _CampaignCase) -> None:
    for row in campaign.summary.rows:
        result = certified_verify(campaign.bundle(row))
        assert result.signature_status == "absent"
        assert result.reexecution_ok is True


# --------------------------------------------------------------------------- #
# 3. Sabotage drills: attribution_correct True for all SABOTAGE_STEP rows.
# --------------------------------------------------------------------------- #


def test_sabotage_drills_attributed_correctly(campaign: _CampaignCase) -> None:
    summary = campaign.summary
    sabotage_rows = [
        r for r in summary.rows
        if r.operator == ChaosOperator.SABOTAGE_STEP.value
    ]
    assert len(sabotage_rows) == 2
    for row in sabotage_rows:
        assert row.target_step == row.seed % 3
        assert row.blamed_step == row.target_step
        assert row.attribution_correct is True
    assert summary.sabotage_drills == 2
    assert summary.sabotage_correct == 2


# --------------------------------------------------------------------------- #
# 4. summary_digest deterministic across two dirs.
# --------------------------------------------------------------------------- #


def test_summary_digest_deterministic_across_dirs(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    out_a = tmp_path_factory.mktemp("camp_a")
    out_b = tmp_path_factory.mktemp("camp_b")
    a = run_campaign(out_a, n_drills=6, base_seed=7)
    b = run_campaign(out_b, n_drills=6, base_seed=7)
    assert a.summary_digest() == b.summary_digest()


# --------------------------------------------------------------------------- #
# 5. Attribution bundles verify unsigned (SignatureStatus.ABSENT).
# --------------------------------------------------------------------------- #


def test_attribution_bundles_verify_unsigned(campaign: _CampaignCase) -> None:
    for row in campaign.summary.rows:
        verification = DisconnectedVerifier().verify(campaign.attribution(row))
        assert verification.signature_status is SignatureStatus.ABSENT
