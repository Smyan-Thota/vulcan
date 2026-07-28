"""CCR chaos campaign runner (P5.2).

Runs N seeded chaos drills end-to-end and persists per-drill evidence: a sealed
chaos bundle, a drop-attribution verdict, a sealed attribution bundle, and the
property-oracle verdicts, all summarized into one ``CampaignSummary`` written
as ``summary.json`` under the campaign root.

Determinism: each drill's seed is ``base_seed + i``; the operator round-robins
over ``[SABOTAGE_STEP, GARBAGE_COMMAND, DISALLOWED_COMMAND]`` by ``i % 3``; the
target step is ``seed % 3``. The summary digest is path-independent: each row
records the drill directory *name* (e.g. ``drill_003``), not its absolute path,
so two identical campaigns in different roots share a digest.

Context: src/vulcan_continuum/ccr/campaign.py — CCR campaign runner.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.ccr.attribution import attribute_by_drop
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.proof_bundle import seal_attribution_bundle
from vulcan_continuum.ccr.properties import check_bundle
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_F3_MANIFEST = _F3_ROOT / "manifest.json"

# Round-robin order for operators across drills.
_OPERATOR_ORDER = (
    ChaosOperator.SABOTAGE_STEP,
    ChaosOperator.GARBAGE_COMMAND,
    ChaosOperator.DISALLOWED_COMMAND,
)


class DrillRow(BaseModel):
    """One drill's inputs, attribution verdict, and property verdicts."""

    model_config = ConfigDict(frozen=True)

    drill: int
    seed: int
    operator: str
    target_step: int
    blamed_step: int | None
    attribution_correct: bool
    bundle_dir: str
    properties: dict[str, bool]


class CampaignSummary(BaseModel):
    """Aggregate over a campaign's drill rows plus sabotage-correctness counts."""

    model_config = ConfigDict(frozen=True)

    rows: tuple[DrillRow, ...]
    drills: int
    sabotage_drills: int
    sabotage_correct: int

    def summary_digest(self) -> str:
        """Canonical SHA-256 over this summary's JSON serialization."""
        return content_digest(self.model_dump(mode="json"))


def run_campaign(out_root: Path, *, n_drills: int, base_seed: int) -> CampaignSummary:
    """Run ``n_drills`` seeded chaos drills and persist per-drill evidence.

    For each drill ``i``: seed = ``base_seed + i``; operator = round-robin over
    ``_OPERATOR_ORDER`` by ``i % 3``; target_step = ``seed % 3``. The chaos
    bundle is built, drop-attributed, property-checked, and the attribution
    verdict is sealed into its own bundle. ``attribution_correct`` is
    ``blamed_step == target_step`` for every operator (each operator's injected
    step is by construction the failure cause); an honest ``None`` blame (e.g.
    a DISALLOWED step that doesn't break the build) records ``False``.

    Each row's ``bundle_dir`` stores the drill directory *name* only, so the
    summary digest is independent of the campaign root. The summary is written
    to ``out_root / "summary.json"`` and returned.
    """
    root = Path(out_root)
    root.mkdir(parents=True, exist_ok=True)

    rows: list[DrillRow] = []
    for i in range(n_drills):
        seed = base_seed + i
        operator = _OPERATOR_ORDER[i % len(_OPERATOR_ORDER)]
        target_step = seed % 3
        drill_name = f"drill_{i:03d}"
        bundle_dir = root / drill_name

        build_chaos_run(
            "f3",
            bundle_dir,
            operator=operator,
            target_step=target_step,
            seed=seed,
        )

        record = attribute_by_drop(
            bundle_dir,
            root / f"{drill_name}_work",
            fixture_root=_F3_ROOT,
        )

        verdict = check_bundle(bundle_dir, _F3_MANIFEST)

        seal_attribution_bundle(
            record,
            bundle_dir,
            root / f"{drill_name}_attribution",
        )

        properties = {v.property_name: v.holds for v in verdict.verdicts}
        attribution_correct = record.blamed_step == target_step

        rows.append(
            DrillRow(
                drill=i,
                seed=seed,
                operator=operator.value,
                target_step=target_step,
                blamed_step=record.blamed_step,
                attribution_correct=attribution_correct,
                bundle_dir=drill_name,
                properties=properties,
            )
        )

    sabotage_drills = sum(
        1 for r in rows if r.operator == ChaosOperator.SABOTAGE_STEP.value
    )
    sabotage_correct = sum(
        1
        for r in rows
        if r.operator == ChaosOperator.SABOTAGE_STEP.value and r.attribution_correct
    )

    summary = CampaignSummary(
        rows=tuple(rows),
        drills=n_drills,
        sabotage_drills=sabotage_drills,
        sabotage_correct=sabotage_correct,
    )

    (root / "summary.json").write_text(
        summary.model_dump_json(indent=2), encoding="utf-8"
    )
    return summary
