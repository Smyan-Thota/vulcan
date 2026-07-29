"""Tests for the CSR self-healing campaign (P9.3).

The end-to-end loop at scale: chaos drill → drop-attribution → revert proposal
→ four acceptance gates → minimize → seal repair bundle → e-process
certification of the healing rate. One campaign of six drills is built via a
module-scoped fixture so the whole module stays under ~3 min.

Interpretation B for verification (confirmed by the parent): a repair bundle is
a provenance record, not an executable tape, so each sealed repair bundle is
verified with ``DisconnectedVerifier`` (crypto integrity; unsigned → ABSENT),
while each drill's source chaos bundle is verified back with ``certified_verify``
(crypto + faithful re-execution; ``reexecution_ok`` must be True). Both checks
are recorded per row via ``source_verified``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from vulcan_continuum.ccr.chaos import ChaosOperator
from vulcan_continuum.ccr.certified_verify import certified_verify
from vulcan_continuum.ccr.eprocess import EProcessVerdict
from vulcan_continuum.ccr.heal_campaign import (
    HealRow,
    HealSummary,
    run_heal_campaign,
)
from vulcan_continuum.evidence.bundle import DisconnectedVerifier
from vulcan_continuum.evidence.signing import SignatureStatus


@dataclass(frozen=True)
class _HealCase:
    out_root: Path
    summary: HealSummary

    def source_bundle(self, row: HealRow) -> Path:
        return self.out_root / f"drill_{row.drill:03d}" / "bundle"

    def attribution_bundle(self, row: HealRow) -> Path:
        return self.out_root / f"drill_{row.drill:03d}" / "attribution_bundle"

    def repair_bundle(self, row: HealRow) -> Path:
        return self.out_root / row.repair_bundle_dir


@pytest.fixture(scope="module")
def heal(tmp_path_factory: pytest.TempPathFactory) -> _HealCase:
    out_root = tmp_path_factory.mktemp("heal")
    summary = run_heal_campaign(out_root, n_drills=6, base_seed=7)
    return _HealCase(out_root=out_root, summary=summary)


# --------------------------------------------------------------------------- #
# 1. Six rows, operators round-robin (rows 0,3 sabotage), summary.json round-trips.
# --------------------------------------------------------------------------- #


def test_campaign_shape_and_roundtrip(heal: _HealCase) -> None:
    summary = heal.summary
    assert len(summary.rows) == 6

    expected_ops = [
        ChaosOperator.SABOTAGE_STEP.value,
        ChaosOperator.GARBAGE_COMMAND.value,
        ChaosOperator.DISALLOWED_COMMAND.value,
    ]
    for i, row in enumerate(summary.rows):
        assert row.operator == expected_ops[i % 3]
        assert row.seed == 7 + i
        assert row.target_step == row.seed % 3
        assert row.drill == i

    assert summary.rows[0].operator == ChaosOperator.SABOTAGE_STEP.value
    assert summary.rows[3].operator == ChaosOperator.SABOTAGE_STEP.value

    summary_path = heal.out_root / "summary.json"
    assert summary_path.is_file()
    reloaded = HealSummary.model_validate_json(summary_path.read_text())
    assert reloaded == summary


# --------------------------------------------------------------------------- #
# 2. Sabotage rows (0, 3): blamed, proposed, accepted, minimized, sealed+verified.
# --------------------------------------------------------------------------- #


def test_sabotage_rows_healed(heal: _HealCase) -> None:
    summary = heal.summary
    sabotage_rows = [
        r for r in summary.rows if r.operator == ChaosOperator.SABOTAGE_STEP.value
    ]
    assert len(sabotage_rows) == 2
    for row in sabotage_rows:
        assert row.blamed_step == row.target_step
        assert row.proposed is True
        assert row.accepted is True
        assert row.kept_hunks is not None
        assert row.kept_hunks >= 1  # minimized, but at least one hunk kept
        assert row.gates == {
            "footprint": True,
            "counterfactual": True,
            "visible_oracle": True,
            "holdout_oracle": True,
        }
        assert row.repair_bundle_dir is not None
        assert row.source_verified is True

    assert summary.sabotage_drills == 2
    assert summary.sabotage_healed == 2


# --------------------------------------------------------------------------- #
# 3. Non-sabotage rows (garbage, disallowed) abstain: proposed False, no repair.
# --------------------------------------------------------------------------- #


def test_non_sabotage_rows_abstain(heal: _HealCase) -> None:
    summary = heal.summary
    abstain_rows = [
        r for r in summary.rows if r.operator != ChaosOperator.SABOTAGE_STEP.value
    ]
    assert len(abstain_rows) == 4
    for row in abstain_rows:
        assert row.blamed_step is None
        assert row.proposed is False
        assert row.accepted is False
        assert row.kept_hunks is None
        assert row.gates == {}
        assert row.repair_bundle_dir is None
        assert row.source_verified is True


# --------------------------------------------------------------------------- #
# 4. Per-bundle-type verification: source chaos bundles certified_verify;
#    sealed repair bundles DisconnectedVerifier (ABSENT).
# --------------------------------------------------------------------------- #


def test_source_bundles_certified_verify_and_repair_bundles_verify(heal: _HealCase) -> None:
    summary = heal.summary
    for row in summary.rows:
        # Source chaos bundle: crypto + faithful re-execution.
        source = certified_verify(heal.source_bundle(row))
        assert source.signature_status == "absent"
        assert source.reexecution_ok is True

        # Attribution bundle: crypto integrity (unsigned).
        attr_verdict = DisconnectedVerifier().verify(heal.attribution_bundle(row))
        assert attr_verdict.signature_status is SignatureStatus.ABSENT

        # Repair bundle: only present for accepted sabotage rows; crypto-only.
        if row.repair_bundle_dir is not None:
            repair_verdict = DisconnectedVerifier().verify(heal.repair_bundle(row))
            assert repair_verdict.signature_status is SignatureStatus.ABSENT


# --------------------------------------------------------------------------- #
# 5. e-process over sabotage rows' accepted flags: not certified at n=2 (1.8^2 < 20).
# --------------------------------------------------------------------------- #


def test_eprocess_honest_at_small_n(heal: _HealCase) -> None:
    verdict = heal.summary.eprocess
    assert isinstance(verdict, EProcessVerdict)
    assert verdict.n == 2
    assert verdict.successes == 2
    assert verdict.certified is False
    assert verdict.crossing_n is None
    assert verdict.final_e == pytest.approx(1.8**2)
    assert verdict.max_e == pytest.approx(1.8**2)
    assert verdict.max_e < 1.0 / 0.05  # 3.24 < 20


# --------------------------------------------------------------------------- #
# 6. summary_digest deterministic and location-independent (relative repair paths).
# --------------------------------------------------------------------------- #


def test_summary_digest_deterministic_across_dirs(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    out_a = tmp_path_factory.mktemp("heal_a")
    out_b = tmp_path_factory.mktemp("heal_b")
    a = run_heal_campaign(out_a, n_drills=6, base_seed=7)
    b = run_heal_campaign(out_b, n_drills=6, base_seed=7)
    assert a.summary_digest() == b.summary_digest()
