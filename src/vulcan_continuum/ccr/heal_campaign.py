"""CSR self-healing campaign (P9.3).

The end-to-end loop at scale: for each seeded chaos drill, attribute the
failure, propose a deterministic footprint-revert, run all four acceptance
gates, minimize an accepted patch to its causal hunks, seal the repair
outcome into its own verifiable bundle, and finally walk an e-process over
the sabotage drills' accepted flags to certify the healing rate.

Drill generation mirrors :func:`campaign.run_campaign`: seed = ``base_seed + i``,
operator round-robins over ``[SABOTAGE_STEP, GARBAGE_COMMAND, DISALLOWED_COMMAND]``
by ``i % 3``, target_step = ``seed % 3``. The campaign builds its own drills
because each drill needs extra per-drill artifacts (attribution bundle, repair
bundle) beyond the chaos campaign's surface.

Verification model (interpretation B, confirmed by the parent): a repair bundle
is a provenance record, not an executable tape, so it is verified with the
``DisconnectedVerifier`` (crypto integrity; unsigned → ABSENT). Each drill's
source chaos bundle — which we just sealed via ``build_chaos_run`` — is verified
back with ``certified_verify`` (crypto + faithful re-execution); if its
``reexecution_ok`` is False the campaign fails closed with :class:`CcrError`
(trust nothing you just wrote). Both checks are recorded per row via
``source_verified``.

Context: src/vulcan_continuum/ccr/heal_campaign.py — CSR self-healing campaign.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.ccr.attribution import attribute_by_drop
from vulcan_continuum.ccr.certified_verify import certified_verify
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.eprocess import EProcessVerdict, eprocess_certify
from vulcan_continuum.ccr.minimize import minimize_proposal
from vulcan_continuum.ccr.proof_bundle import (
    seal_attribution_bundle,
    seal_repair_bundle,
)
from vulcan_continuum.ccr.proposers.protocol import RepairProposer, RevertProposer
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.bundle import DisconnectedVerifier

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_F3_MANIFEST = _F3_ROOT / "manifest.json"

# Round-robin order for operators across drills — identical to
# campaign.run_campaign's order so drill generation semantics match exactly.
_OPERATOR_ORDER = (
    ChaosOperator.SABOTAGE_STEP,
    ChaosOperator.GARBAGE_COMMAND,
    ChaosOperator.DISALLOWED_COMMAND,
)


class HealRow(BaseModel):
    """One drill's inputs, attribution, repair verdict, and bundle paths."""

    model_config = ConfigDict(frozen=True)

    drill: int
    seed: int
    operator: str
    target_step: int
    blamed_step: int | None
    proposed: bool
    accepted: bool
    kept_hunks: int | None
    gates: dict[str, bool]
    repair_bundle_dir: str | None
    source_verified: bool
    proposer_id: str | None = None


class HealSummary(BaseModel):
    """Aggregate over a heal campaign's rows plus sabotage-healing counts and the
    e-process verdict over the sabotage rows' accepted flags."""

    model_config = ConfigDict(frozen=True)

    rows: tuple[HealRow, ...]
    sabotage_drills: int
    sabotage_healed: int
    eprocess: EProcessVerdict

    def summary_digest(self) -> str:
        """Canonical SHA-256 over this summary's JSON serialization.

        ``repair_bundle_dir`` is stored relative to ``out_root`` so the digest is
        location-independent: two identical campaigns in different roots share a
        digest.
        """
        return content_digest(self.model_dump(mode="json"))


def run_heal_campaign(
    out_root: Path,
    *,
    n_drills: int,
    base_seed: int,
    proposers: Sequence[RepairProposer] | None = None,
) -> HealSummary:
    """Run ``n_drills`` seeded self-healing drills and persist per-drill evidence.

    For each drill ``i``: seed = ``base_seed + i``; operator = round-robin over
    ``_OPERATOR_ORDER`` by ``i % 3``; target_step = ``seed % 3``. The chaos
    bundle is built (and sealed) at ``drill_<i>/bundle``, then verified back with
    :func:`certified_verify` (fail closed if it does not re-execute). Drop
    attribution runs into ``drill_<i>/work/attribute`` and its verdict is sealed
    at ``drill_<i>/attribution_bundle``. The revert proposer then runs against
    the bundle, blame, and the F3 manifest allowlist.

    ``proposers`` selects the repair-proposer chain tried per drill, in order:
    the first proposer that returns a non-``None`` proposal wins; if every
    proposer abstains the row records honest abstention. The default
    ``(RevertProposer(),)`` preserves the original single-revert behavior
    exactly — :class:`RevertProposer` delegates to :func:`propose_revert`
    unchanged. Each proposer gets its own ``work/propose_<id>`` scratch dir so a
    live proposer that abstains mid-flight cannot collide with the fallback.

    When the proposer abstains (returns ``None`` — attribution blamed nothing,
    or the blamed step mutated nothing revertible), the row records honest
    abstention: ``proposed=False``, ``gates={}``, no repair bundle. This is
    exactly attribution's own abstention: garbage/disallowed drills never break
    the oracle, so attribution blames nothing and no repair is attempted.

    Otherwise the proposal is fed to :func:`attempt_repair` (all four gates,
    fixed order). When accepted, :func:`minimize_proposal` shrinks the patch to
    its causal hunk set; if minimization kept fewer hunks than the original, the
    minimized proposal is re-run through :func:`attempt_repair` once (it re-passes
    all four gates — minimization only kept accepted candidates) and THAT outcome
    is what gets sealed, so the sealed repair bundle proves the minimal patch.
    When minimization kept all original hunks, the original outcome is sealed
    directly. The sealed repair bundle is verified with the
    :class:`DisconnectedVerifier` (unsigned → ABSENT).

    Finally :func:`eprocess_certify` walks the sabotage rows' ``accepted`` flags
    in drill order (p0=0.5, p1=0.9, delta=0.05). The summary is written to
    ``out_root / "summary.json"`` and returned.
    """
    root = Path(out_root)
    root.mkdir(parents=True, exist_ok=True)

    chain = (RevertProposer(),) if proposers is None else tuple(proposers)
    manifest = json.loads(_F3_MANIFEST.read_text(encoding="utf-8"))

    rows: list[HealRow] = []
    for i in range(n_drills):
        seed = base_seed + i
        operator = _OPERATOR_ORDER[i % len(_OPERATOR_ORDER)]
        target_step = seed % 3
        drill_name = f"drill_{i:03d}"
        drill_root = root / drill_name
        bundle_dir = drill_root / "bundle"

        build_chaos_run(
            "f3",
            bundle_dir,
            operator=operator,
            target_step=target_step,
            seed=seed,
        )

        # Trust nothing we just wrote: verify the source chaos bundle back with
        # certified_verify (crypto + faithful re-execution). Fail closed if it
        # does not re-execute to the recorded outcome.
        source_result = certified_verify(bundle_dir)
        if not source_result.reexecution_ok:
            raise CcrError(
                f"source chaos bundle for drill {i} failed certified_verify "
                f"(reexecution_ok=False): {bundle_dir}"
            )
        source_verified = source_result.reexecution_ok

        record = attribute_by_drop(
            bundle_dir,
            drill_root / "work" / "attribute",
            fixture_root=_F3_ROOT,
        )

        attribution_bundle_dir = drill_root / "attribution_bundle"
        seal_attribution_bundle(record, bundle_dir, attribution_bundle_dir)

        proposal = None
        used_proposer_id: str | None = None
        for proposer in chain:
            candidate = proposer.propose(
                bundle_dir,
                record,
                drill_root / "work" / f"propose_{proposer.proposer_id}",
                manifest=manifest,
            )
            if candidate is not None:
                proposal = candidate
                used_proposer_id = proposer.proposer_id
                break

        if proposal is None:
            rows.append(
                HealRow(
                    drill=i,
                    seed=seed,
                    operator=operator.value,
                    target_step=target_step,
                    blamed_step=record.blamed_step,
                    proposed=False,
                    accepted=False,
                    kept_hunks=None,
                    gates={},
                    repair_bundle_dir=None,
                    source_verified=source_verified,
                    proposer_id=None,
                )
            )
            continue

        outcome = attempt_repair(
            bundle_dir,
            proposal,
            record,
            drill_root / "work" / "attempt",
            fixture_root=_F3_ROOT,
        )
        gates = {g.gate: g.passed for g in outcome.gates}

        if not outcome.accepted:
            rows.append(
                HealRow(
                    drill=i,
                    seed=seed,
                    operator=operator.value,
                    target_step=target_step,
                    blamed_step=record.blamed_step,
                    proposed=True,
                    accepted=False,
                    kept_hunks=None,
                    gates=gates,
                    repair_bundle_dir=None,
                    source_verified=source_verified,
                    proposer_id=used_proposer_id,
                )
            )
            continue

        min_result = minimize_proposal(
            bundle_dir,
            proposal,
            record,
            drill_root / "work" / "minimize",
            fixture_root=_F3_ROOT,
        )

        # If minimization kept fewer hunks than the original, re-run attempt_repair
        # with the minimized proposal and seal THAT outcome (it re-passes all four
        # gates — minimization only kept accepted candidates). When minimization
        # kept all original hunks, seal the original outcome directly.
        if min_result.kept_hunks < min_result.original_hunks:
            seal_outcome = attempt_repair(
                bundle_dir,
                min_result.minimized,
                record,
                drill_root / "work" / "attempt_min",
                fixture_root=_F3_ROOT,
            )
            if not seal_outcome.accepted:
                raise CcrError(
                    f"minimized proposal for drill {i} was not accepted on re-run "
                    f"(minimization invariant violated)"
                )
        else:
            seal_outcome = outcome

        repair_bundle_path = drill_root / "repair_bundle"
        seal_repair_bundle(
            seal_outcome,
            bundle_dir,
            attribution_bundle_dir,
            repair_bundle_path,
        )

        # Verify the sealed repair bundle's crypto integrity (a repair bundle is
        # a provenance record, not an executable tape, so DisconnectedVerifier is
        # its integrity model). Unsigned → ABSENT; a tamper raises here (fail closed).
        DisconnectedVerifier().verify(repair_bundle_path)

        rows.append(
            HealRow(
                drill=i,
                seed=seed,
                operator=operator.value,
                target_step=target_step,
                blamed_step=record.blamed_step,
                proposed=True,
                accepted=True,
                kept_hunks=min_result.kept_hunks,
                gates=gates,
                repair_bundle_dir=f"{drill_name}/repair_bundle",
                source_verified=source_verified,
                proposer_id=used_proposer_id,
            )
        )

    sabotage_drills = sum(
        1 for r in rows if r.operator == ChaosOperator.SABOTAGE_STEP.value
    )
    sabotage_healed = sum(
        1
        for r in rows
        if r.operator == ChaosOperator.SABOTAGE_STEP.value and r.accepted
    )

    sabotage_outcomes = [
        r.accepted for r in rows if r.operator == ChaosOperator.SABOTAGE_STEP.value
    ]
    eprocess = eprocess_certify(
        sabotage_outcomes, p0=0.5, p1=0.9, delta=0.05
    )

    summary = HealSummary(
        rows=tuple(rows),
        sabotage_drills=sabotage_drills,
        sabotage_healed=sabotage_healed,
        eprocess=eprocess,
    )

    (root / "summary.json").write_text(
        summary.model_dump_json(indent=2), encoding="utf-8"
    )
    return summary
