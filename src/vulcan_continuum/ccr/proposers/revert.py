"""CSR deterministic footprint-revert proposer (P8.1).

A zero-LLM proposer that works fully offline and is provably correct for
state-corruption failures: given a sealed failed bundle and a causal
attribution record, revert exactly the files the blamed step mutated to their
pre-step content, reconstructed by prefix replay. It never guesses: when there
is no blame, no footprint, or no in-lease revertible file, it returns ``None``
(honest abstention) instead of emitting a patch.

v1 scope, explicit by design: only ``modified`` footprint files are
revertible. An ``added`` file's pre-step state is absence, which a whole-file
:class:`RepairPatch` cannot express, and ``removed`` files are outside the
drill surface; both kinds are skipped. The holdout oracle is never imported or
consulted here — the proposer sees only the bundle, the blame, and the
manifest allowlist.

Context: src/vulcan_continuum/ccr/proposers/revert.py — CSR revert proposer.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from vulcan_continuum.ccr.attribution import CausalAttributionRecord
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.repair_types import (
    FORBIDDEN_PATH_PARTS,
    RepairPatch,
    RepairProposal,
)
from vulcan_continuum.ccr.state import replay_prefix, step_footprint

REVERT_PROPOSER_ID = "revert_v1"


def propose_revert(
    bundle_dir: Path,
    attribution: CausalAttributionRecord,
    work_dir: Path,
    *,
    manifest: Mapping[str, object],
) -> RepairProposal | None:
    """Propose reverting the blamed step's mutated files to pre-step content.

    Returns ``None`` — honest abstention, never a guessed patch — when:

    * ``attribution.blamed_step`` is ``None`` (attribution itself abstained);
    * the blamed step's footprint is empty (pure behavioral failures mutate
      nothing, so there is nothing to revert);
    * no footprint file is ``modified`` (v1 reverts modifications only);
    * every modified file falls outside ``manifest["allowed_paths"]`` or
      carries a :data:`FORBIDDEN_PATH_PARTS` path part — such files are
      skipped, and if all are skipped there is nothing left to propose.

    Otherwise the proposal carries one whole-file patch per remaining
    modified file, with content read from the prefix-replayed workspace as it
    was immediately before the blamed step, bound to the bundle's real
    ``tape_digest()`` and the attribution's ``blamed_step``. *work_dir* is
    scratch space for the replays and must not collide with other runs.
    """
    if attribution.blamed_step is None:
        return None
    blamed_step = attribution.blamed_step

    tape, store = load_tape_from_bundle(bundle_dir)
    footprint = step_footprint(tape, store, work_dir / "footprint", step=blamed_step)
    if not footprint:
        return None

    modified = [delta.file_relpath for delta in footprint if delta.change == "modified"]
    if not modified:
        return None

    allowed_raw = manifest.get("allowed_paths")
    allowed_paths = (
        {str(path) for path in allowed_raw} if isinstance(allowed_raw, list) else set()
    )

    revertible: list[str] = []
    skipped: list[str] = []
    for relpath in modified:
        in_lease = relpath in allowed_paths
        forbidden = any(
            part in FORBIDDEN_PATH_PARTS for part in Path(relpath).parts
        )
        if in_lease and not forbidden:
            revertible.append(relpath)
        else:
            skipped.append(relpath)
    if not revertible:
        return None

    pre_ws = replay_prefix(tape, store, work_dir / "pre", upto_step=blamed_step)
    patches = tuple(
        RepairPatch(
            file_relpath=relpath,
            new_content=(pre_ws / relpath).read_text(encoding="utf-8"),
        )
        for relpath in revertible
    )

    rationale = (
        f"revert files mutated by blamed step {blamed_step} "
        "to their pre-step content"
    )
    if skipped:
        rationale += f"; skipped paths outside the repair lease: {skipped}"

    return RepairProposal(
        tape_digest=tape.tape_digest(),
        blamed_step=blamed_step,
        proposer_id=REVERT_PROPOSER_ID,
        rationale=rationale,
        patches=patches,
    )
